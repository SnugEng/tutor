"""Generate the reporting-verb reference audio, preserving any completed MP3."""
import argparse
import asyncio
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PAGE = HERE / "reportingverbs.html"
AUDIO = HERE / "audio_reporting"
VOICE = "en-GB-SoniaNeural"

sys.path.insert(0, str(REPO / "vocabulary"))
from gen_all_audio_b2 import valid

def plan():
    source = PAGE.read_text(encoding="utf-8-sig")
    match = re.search(r'<script type="application/json" id="reporting-audio-plan">(.*?)</script>', source, re.S)
    if not match:
        raise ValueError("Missing reporting audio plan")
    clips = json.loads(match[1])
    keys = re.findall(r'data-say="([^"]+)"', source)
    if set(keys) != set(clips) or len(keys) != 44:
        raise ValueError("Audio controls do not match the reference plan")
    if len(clips) != 35 or not all(re.fullmatch(r'[a-z0-9_]+', k) and isinstance(v,str) and v.strip() for k,v in clips.items()):
        raise ValueError("Expected 13 verbs and 22 example recordings")
    if len(re.findall(r"const reportingAudioReady=new Set\(\[.*?\]\);", source,re.S)) != 1:
        raise ValueError("Missing reporting audio availability manifest")
    return clips

def refresh(clips):
    good = [key for key in clips if valid(AUDIO / (key + ".mp3"))]
    source = PAGE.read_text(encoding="utf-8-sig")
    updated, count = re.subn(r"const reportingAudioReady=new Set\(\[.*?\]\);",
        lambda _: "const reportingAudioReady=new Set(" + json.dumps(good,separators=(",",":")) + ");",source,flags=re.S)
    if count != 1:
        raise ValueError("Invalid reporting audio availability manifest")
    if updated != source:
        target = PAGE.with_name(PAGE.name + ".audio-tmp")
        target.write_text(updated,encoding="utf-8")
        target.replace(PAGE)
    return len(good)

async def generate(clips):
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg is required for validated audio generation")
    from repair_vocabulary_audio import render
    AUDIO.mkdir(exist_ok=True)
    missing = [key for key in clips if not (AUDIO / (key + ".mp3")).exists()]
    failed = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for index, key in enumerate(missing,1):
                dest = AUDIO / (key + ".mp3")
                temporary = Path(tmp) / (key + ".mp3")
                for attempt in range(1,4):
                    try:
                        if dest.exists():
                            break
                        await render(temporary, {"voice":VOICE,"parts":[{"speak":clips[key]}]})
                        if not valid(temporary):
                            raise ValueError("MP3 validation failed")
                        with dest.open("xb") as out:
                            out.write(temporary.read_bytes())
                        print(f"[{index}/{len(missing)}] OK {key}",flush=True)
                        break
                    except Exception as exc:
                        print(f"{key}: attempt {attempt}/3: {exc}",flush=True)
                        if attempt == 3:
                            failed.append(key)
                        else:
                            await asyncio.sleep(2**attempt)
                await asyncio.sleep(0.25)
    finally:
        print(f"Audio ready: {refresh(clips)}/{len(clips)} clips",flush=True)
    invalid=[key for key in clips if (AUDIO/(key+".mp3")).exists() and not valid(AUDIO/(key+".mp3"))]
    if invalid:
        print("Existing invalid files preserved: "+", ".join(invalid),file=sys.stderr)
    return int(bool(failed or invalid))

def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--generate",action="store_true")
    args=parser.parse_args()
    clips=plan()
    missing=[key for key in clips if not (AUDIO/(key+".mp3")).exists()]
    invalid=[key for key in clips if (AUDIO/(key+".mp3")).exists() and not valid(AUDIO/(key+".mp3"))]
    print(f"13 reporting verbs + 22 examples = {len(clips)} clips; {len(missing)} missing; {len(invalid)} existing invalid.")
    if args.generate:
        return asyncio.run(generate(clips))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
