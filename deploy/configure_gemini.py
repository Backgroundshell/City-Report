"""Enter Gemini credentials privately on the server. Does not restart containers."""
import argparse
import getpass
import os
from pathlib import Path
import re
import tempfile
import warnings


def update_environment(path, key, model=None):
    path = Path(path)
    if not path.is_file():
        raise ValueError("Create the production environment file before configuring Gemini.")
    if not key or any(char.isspace() or ord(char) < 32 for char in key):
        raise ValueError("Enter a nonempty, single-line API key without whitespace.")
    if model is not None and not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        raise ValueError("Enter a Gemini model identifier.")
    # Single-quoted dotenv values preserve dollars without Compose interpolation.
    updates = {"GEMINI_API_KEY": "'" + key.replace("'", "\\'") + "'"}
    if model is not None:
        updates["GEMINI_MODEL"] = model
    content = []
    written = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        name = match[1] if match else None
        if name in updates:
            if name not in written:
                content.append(name + "=" + updates[name])
                written.add(name)
        else:
            content.append(line)
    content.extend(name + "=" + value for name, value in updates.items() if name not in written)
    descriptor, temporary = tempfile.mkstemp(prefix=".env.gemini-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
            output.write("\n".join(content) + "\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path,
                        default=Path(__file__).resolve().parents[1] / ".env.production")
    parser.add_argument("--model")
    args = parser.parse_args(argv)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("Gemini API key (hidden input): ").strip()
        update_environment(args.env_file, key, args.model)
    except (OSError, ValueError, getpass.GetPassWarning, EOFError):
        print("Configuration was not completed. Use an interactive server terminal and an existing writable environment file.")
        return 1
    print("Gemini configuration saved privately. No containers were changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
