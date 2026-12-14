"""Reject database artifacts in a clean checkout or a supplied path manifest.

This program never calls Git, reads its index, or changes inspected files.
Run the filesystem scan on a clean source checkout, not a development data folder.
"""
import argparse
import bz2
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import zipfile
import zlib

PREFIX_BYTES = 64 * 1024
DECOMPRESSED_BYTES = 4096
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 128
DATABASE_SUFFIXES = ('.db', '.sqlite', '.sqlite3', '.dump', '.backup', '.bak')
SIDECAR_SUFFIXES = tuple(extension + ending for extension in ('.db', '.sqlite', '.sqlite3')
                         for ending in ('-wal', '-shm', '-journal'))
ARCHIVE_SUFFIXES = ('.gz', '.bz2', '.xz', '.zip', '.zst', '.7z', '.tar', '.tgz')


def filename_reason(name):
    name = PurePosixPath(name.replace('\\', '/')).name.casefold()
    if name == 'codex.md':
        return 'local Codex coordination file must not be committed'
    compressed = False
    while any(name.endswith(suffix) for suffix in ARCHIVE_SUFFIXES):
        suffix = next(value for value in ARCHIVE_SUFFIXES if name.endswith(value))
        name = name[:-len(suffix)]
        compressed = True
    if name.endswith(DATABASE_SUFFIXES + SIDECAR_SUFFIXES) or re.search(r'\.(?:db|sqlite|sqlite3|dump|backup|bak)[.-]', name):
        return 'database, backup or SQLite sidecar filename'
    if compressed and name.endswith('.sql'):
        return 'compressed SQL export'
    return None


def content_reason(prefix):
    if prefix.startswith(b'SQLite format 3\x00'):
        return 'SQLite database content'
    if prefix.startswith(b'PGDMP'):
        return 'PostgreSQL custom-format dump content'
    if prefix[:4] in (b'\x37\x7f\x06\x82', b'\x37\x7f\x06\x83'):
        return 'SQLite write-ahead log content'
    sample = prefix.lstrip(b'\xef\xbb\xbf \r\n\t')
    if sample.startswith(b'--'):
        for line in sample.splitlines()[:8]:
            if line.strip() and not line.lstrip().startswith(b'--'):
                break
            if any(marker in line.lower() for marker in (
                    b'postgresql database dump', b'mysql dump', b'mariadb dump', b'sqlite database dump')):
                return 'SQL database dump header'
    compact = re.sub(rb'\s+', b'', sample[:DECOMPRESSED_BYTES]).upper()
    if (compact.startswith(b'PRAGMAFOREIGN_KEYS=OFF;') and
            b'BEGINTRANSACTION;' in compact[:256] and b'INSERTINTO' in compact):
        return 'SQLite data export'
    return None


def compressed_reason(prefix):
    try:
        if prefix.startswith(b'\x1f\x8b'):
            decoded = zlib.decompressobj(31).decompress(prefix, DECOMPRESSED_BYTES)
        elif prefix.startswith(b'BZh'):
            decoded = bz2.BZ2Decompressor().decompress(prefix, max_length=DECOMPRESSED_BYTES)
        elif prefix.startswith(b'\xfd7zXZ\x00'):
            decoded = lzma.LZMADecompressor(memlimit=32 * 1024 * 1024).decompress(prefix, max_length=DECOMPRESSED_BYTES)
        else:
            return None
    except (OSError, EOFError, ValueError, zlib.error, lzma.LZMAError):
        return 'compressed content could not be inspected within the safety budget'
    reason = content_reason(decoded)
    return 'compressed ' + reason if reason else None


def inspect_file(path):
    with path.open('rb') as stream:
        prefix = stream.read(PREFIX_BYTES)
    reason = content_reason(prefix) or compressed_reason(prefix)
    if reason:
        return reason
    if prefix.startswith((b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08')):
        if path.stat().st_size > MAX_ARCHIVE_BYTES:
            return 'ZIP archive exceeds the bounded inspection size'
        try:
            with zipfile.ZipFile(path) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_ARCHIVE_ENTRIES:
                    return 'ZIP archive exceeds the bounded entry count'
                for entry in entries:
                    if entry.is_dir():
                        continue
                    if filename_reason(entry.filename):
                        return 'ZIP archive contains a forbidden source filename'
                    with archive.open(entry) as member:
                        header = member.read(DECOMPRESSED_BYTES)
                    if content_reason(header) or compressed_reason(header):
                        return 'ZIP archive contains database or dump content'
                    if header.startswith((b'PK\x03\x04', b'PK\x05\x06')):
                        return 'nested ZIP archive requires separate source review'
        except (OSError, ValueError, RuntimeError, NotImplementedError, zipfile.BadZipFile):
            return 'ZIP archive could not be inspected safely'
    return None


def checkout_paths(root):
    for directory, children, files in os.walk(root, followlinks=False):
        children[:] = sorted(child for child in children if child != '.git')
        parent = Path(directory)
        for child in children[:]:
            path = parent / child
            if path.is_symlink():
                yield path.relative_to(root).as_posix()
                children.remove(child)
        for name in sorted(files):
            yield (parent / name).relative_to(root).as_posix()


def check_paths(root, paths):
    root = root.resolve()
    findings = []
    for supplied in paths:
        name = supplied.replace('\\', '/')
        relative = PurePosixPath(name)
        if relative.is_absolute() or '..' in relative.parts or re.match(r'^[A-Za-z]:', name) or '\x00' in name:
            findings.append((name, 'unsafe source path'))
            continue
        if not relative.parts or relative.parts[0] == '.git':
            findings.append((name, 'reserved or empty source path'))
            continue
        if any(part.casefold() in ('.artifacts', '.private', 'private-reviews', 'backups') for part in relative.parts[:-1]):
            findings.append((name, 'private runtime or review directory must not be committed'))
            continue
        reason = filename_reason(name)
        if reason:
            findings.append((name, reason))
            continue
        path = root.joinpath(*relative.parts)
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                reason = 'source symlinks are not inspected'
            elif not stat.S_ISREG(path.stat().st_mode):
                reason = 'source path is not a regular file'
            else:
                reason = inspect_file(path)
        except OSError:
            reason = 'source file could not be inspected'
        if reason:
            findings.append((name, reason))
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--paths-file', type=Path, help='Raw UTF-8, NUL-separated paths exported by the owner; Git is never invoked.')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not root.is_dir():
        parser.error('Source root must be a directory.')
    if args.paths_file:
        try:
            content = args.paths_file.read_bytes()
            if content and not content.endswith(b'\x00'):
                parser.error('Path manifest must contain raw NUL-terminated UTF-8 paths.')
            paths = [name.decode('utf-8') for name in content.split(b'\x00') if name]
        except UnicodeDecodeError:
            parser.error('Path manifest must use raw UTF-8 bytes, not a shell text encoding.')
        except OSError:
            parser.error('Path manifest could not be read.')
    else:
        paths = checkout_paths(root)
    findings = check_paths(root, paths)
    for name, reason in findings:
        print(json.dumps(name, ensure_ascii=True) + ': ' + reason, file=sys.stderr)
    if findings:
        print('FAIL: database/source safeguards. Keep runtime data private and remove it from source tracking without deleting working databases.', file=sys.stderr)
        return 1
    print('PASS: inspected source paths contain no recognized database snapshots or exports.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
