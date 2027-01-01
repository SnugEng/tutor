"""Generate missing Destination B2 irregular-verb recordings, reusing B1 audio.

Run locally for a read-only plan: python grammar/gen_irr_audio_b2.py --check
GitHub Actions runs --generate with the project's established UK voice.
Existing MP3s are never overwritten.
"""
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
PAGE = HERE / "irrverpastb2.html"
AUDIO = HERE / "audio_irr"
VOICE = "en-GB-SoniaNeural"

sys.path.insert(0, str(REPO / "vocabulary"))
from gen_all_audio_b2 import valid

CONTEXT = {
    # Use a clear grammatical context for the two pronunciations of wind/wound.
    "wind": {"speak": "Please wind the clock.", "keep": "wind"},
    "wound": {"speak": "The clock was wound.", "keep": "wound"},
    "read": {"speak": "I read every day.", "keep": "read"},
    "read_past": {"speak": "Yesterday I read.", "keep": "read"},
    "lead": {"speak": "Please lead the way.", "keep": "lead"},
    "tear": {"speak": "Don't tear the paper.", "keep": "tear"},
}

def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")

def plan():
    source = PAGE.read_text(encoding="utf-8-sig")
    match = re.search(r"const\s+IRR\s*=\s*\[(.*?)\n\s*\];", source, re.S)
    if not match:
        raise ValueError("IRR data array missing from B2 page")
    records, clips = [], {}
    for obj in re.findall(r"\{[^{}]+\}", match.group(1)):
        fields = {}
        for key in ("inf", "ps", "pp"):
            m = re.search(r"(?:[\"']?" + key + r"[\"']?)\s*:\s*([\"'])(.*?)\1", obj)
            if not m:
                raise ValueError(f"{key} missing in IRR record: {obj}")
            fields[key] = m[2]
        records.append(fields["inf"])
        for form in (fields["inf"], *fields["ps"].split(" / "), *fields["pp"].split(" / ")):
            key = slug(form)
            clips[key] = CONTEXT.get(key, {"speak": form + "."})
        if fields["inf"] == "read":
            clips["read_past"] = CONTEXT["read_past"]
    if len(records) != 126 or len(set(records)) != len(records):
        raise ValueError(f"Expected 126 distinct B2 verbs, got {len(records)}")
    if len(re.findall(r"const audioFiles=new Set\(\[.*?\]\);", source, flags=re.S)) != 1:
        raise ValueError("B2 audio availability manifest was not found")
    return dict(sorted(clips.items()))

def available(clips):
    return [key for key in clips if valid(AUDIO / (key + ".mp3"))]

def refresh_manifest(clips):
    good = available(clips)
    source = PAGE.read_text(encoding="utf-8-sig")
    updated, count = re.subn(
        r"const audioFiles=new Set\(\[.*?\]\);",
        lambda _: "const audioFiles=new Set(" + json.dumps(good, separators=(",", ":")) + ");",
        source, flags=re.S,
    )
    if count != 1:
        raise ValueError("B2 audio availability manifest changed")
    if updated != source:
        target = PAGE.with_name(PAGE.name + ".audio-tmp")
        target.write_text(updated, encoding="utf-8")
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
        # Temporary files remain outside the repository. Completed tracks can be
        # committed immediately, and a later run resumes only the absent ones.
        with tempfile.TemporaryDirectory() as tmp:
            for index, key in enumerate(missing, 1):
                dest = AUDIO / (key + ".mp3")
                temporary = Path(tmp) / (key + ".mp3")
                for attempt in range(1, 4):
                    try:
                        if dest.exists():
                            break
                        await render(temporary, {"voice": VOICE, "parts": [clips[key]]})
                        if not valid(temporary):
                            raise ValueError("MP3 validation failed")
                        # Exclusive creation protects existing B1 recordings.
                        with dest.open("xb") as out:
                            out.write(temporary.read_bytes())
                        print(f"[{index}/{len(missing)}] OK {key}", flush=True)
                        break
                    except Exception as exc:
                        print(f"{key}: attempt {attempt}/3: {exc}", flush=True)
                        if attempt == 3:
                            failed.append(key)
                        else:
                            await asyncio.sleep(2 ** attempt)
                await asyncio.sleep(0.25)
    finally:
        ready = refresh_manifest(clips)
        print(f"Audio ready: {ready}/{len(clips)} forms", flush=True)
    if failed:
        print("Failed: " + ", ".join(failed), file=sys.stderr)
        return 1
    invalid = [key for key in clips if (AUDIO / (key + ".mp3")).exists() and not valid(AUDIO / (key + ".mp3"))]
    if invalid:
        print("Existing invalid files were preserved: " + ", ".join(invalid), file=sys.stderr)
        return 1
    return 0

def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--generate", action="store_true")
    args = parser.parse_args()
    clips = plan()
    missing = [key for key in clips if not (AUDIO / (key + ".mp3")).exists()]
    invalid = [key for key in clips if (AUDIO / (key + ".mp3")).exists() and not valid(AUDIO / (key + ".mp3"))]
    print(f"126 verbs; {len(clips)} unique recordings; {len(missing)} missing; {len(invalid)} existing invalid.")
    print("Missing: " + ", ".join(missing))
    if invalid:
        print("Existing invalid (not overwritten): " + ", ".join(invalid))
    if args.generate:
        return asyncio.run(generate(clips))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
