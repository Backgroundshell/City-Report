"""Exec ffprobe in a restricted child; no network protocols or user options."""
import os
import shutil
import sys

if os.name!='nt':
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(384*1024**2,384*1024**2))
    resource.setrlimit(resource.RLIMIT_CPU,(6,6))
    resource.setrlimit(resource.RLIMIT_NOFILE,(32,32))
tool=shutil.which('ffprobe')
if tool is None:raise SystemExit(1)
os.execv(tool,[tool,'-v','error','-protocol_whitelist','file','-format_whitelist','mov,matroska,webm',
    '-max_alloc','67108864','-max_streams','16','-threads','1','-probesize','1048576',
    '-analyzeduration','2000000','-show_entries','stream=codec_type,codec_name,width,height',
    '-of','json','-i',sys.argv[1]])
