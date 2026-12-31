"""Generate only Destination B2 UK / US reference recordings. Use --check to preview."""
import argparse
import asyncio
from dataclasses import dataclass
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
UNITS = tuple(range(2, 29, 2))
VOICES = {"uk": "en-GB-SoniaNeural", "us": "en-US-JennyNeural"}


@dataclass
class Unit:
    n: int
    page: Path
    folder: Path
    clips: dict[str, tuple[str, str]]


def load_unit(n):
    page = HERE / f"DB2U{n}voc.html"
    if page.is_symlink():
        raise ValueError(f"Unexpected link for {page.name}")
    html = page.read_text(encoding="utf-8-sig")
    if len(re.findall(r'data-uk-us="(?:pending|ready)"', html)) != 1 or 'data-audio="ready"' not in html:
        raise ValueError(f"Install the UK / US version of {page.name} after the main B2 audio run.")
    cfg = json.loads(html.split('id="unit-data">', 1)[1].split('</script>', 1)[0])
    pairs = json.loads(html.split('id="regional-data">', 1)[1].split('</script>', 1)[0])
    directory = cfg["audioDir"]
    folder = HERE / directory
    if directory not in {f"audioB2U{n}/", f"audio-b2-{n}/"} or folder.is_symlink():
        raise ValueError(f"Unexpected audio directory for {page.name}")
    if not pairs or len(pairs) != len(cfg["regions"]):
        raise ValueError(f"Unit {n}: incomplete UK / US table")
    clips = {}
    for pair in pairs:
        for side, voice in VOICES.items():
            if not pair[side]:
                raise ValueError(f"Unit {n}: missing {side} term")
            for row in pair[side]:
                text = row["term"].strip()
                slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
                name = row["clip"]
                if not slug or name != f"ukus_{side}_{slug}" or len(name) > 220:
                    raise ValueError(f"Unit {n}: invalid clip {name!r}")
                if clips.setdefault(name, (text, voice)) != (text, voice):
                    raise ValueError(f"Unit {n}: conflicting pronunciations for {name}")
    return Unit(n, page, folder, clips)


def valid(path):
    """Check a sequence of complete MPEG Layer III frames, not just the suffix."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size < 1024:
        return False
    buf = path.read_bytes()
    i = 0
    if buf[:3] == b"ID3":
        i = 10 + sum((b & 127) << (7 * (3-j)) for j,b in enumerate(buf[6:10]))
        if buf[5] & 16:
            i += 10
    count = 0
    while i + 4 <= len(buf):
        if len(buf)-i == 128 and buf[i:i+3] == b"TAG":
            i += 128
            break
        a,b,c = buf[i:i+3]
        version = (b >> 3) & 3
        sample = (c >> 2) & 3
        rate = c >> 4
        if a != 255 or b & 0xE6 != 0xE2 or version == 1 or sample == 3 or rate in (0,15):
            return False
        hz = (44100,48000,32000)[sample] // (1 if version==3 else 2 if version==2 else 4)
        rates = ((0,32,40,48,56,64,80,96,112,128,160,192,224,256,320)
                 if version==3 else (0,8,16,24,32,40,48,56,64,80,96,112,128,144,160))
        i += (144000 if version==3 else 72000) * rates[rate] // hz + ((c >> 1) & 1)
        count += 1
    return count >= 5 and i == len(buf)


def activate(unit):
    if any(not valid(unit.folder / (k+".mp3")) for k in unit.clips):
        raise RuntimeError(f"Unit {unit.n} is incomplete. Audio controls remain unchanged.")
    old = unit.page.read_bytes()
    new = old.replace(b'data-uk-us="pending"', b'data-uk-us="ready"', 1)
    if old != new:
        temp = unit.page.with_suffix(".html.part")
        temp.write_bytes(new)
        temp.replace(unit.page)


async def generate(unit):
    import edge_tts
    unit.folder.mkdir(exist_ok=True)
    total = len(unit.clips)
    saved = 0
    for i, (name, (speech, voice)) in enumerate(unit.clips.items(), 1):
        output = unit.folder / (name + ".mp3")
        if valid(output):
            continue
        tmp = output.with_suffix(".mp3.part")
        if tmp.is_symlink() or output.is_symlink():
            raise ValueError(f"Unexpected file link for {name}")
        for attempt in range(5):
            try:
                request = edge_tts.Communicate(speech, voice)
                await asyncio.wait_for(request.save(str(tmp)), timeout=60)
                if not valid(tmp):
                    raise ValueError("Missing or incomplete MP3")
                tmp.replace(output)
                saved += 1
                print(f"Unit {unit.n} {i}/{total}: {name}", flush=True)
                break
            except Exception as exc:
                tmp.unlink(missing_ok=True)
                if attempt == 4:
                    raise RuntimeError(f"Unit {unit.n}, {name}: rerun to resume") from exc
                delay = 3 * 2**attempt
                print(f"{name}: {type(exc).__name__}. Retrying in {delay}s", flush=True)
                await asyncio.sleep(delay)
        await asyncio.sleep(0.35)
    activate(unit)
    print(f"Unit {unit.n} ready: {saved} new, {total-saved} already present.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unit", choices=["all"]+[str(n) for n in UNITS], default="all")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Validate the plan only (default)")
    mode.add_argument("--generate", action="store_true", help="Use Edge TTS, then activate listening")
    mode.add_argument("--folder", action="store_true", help="Print one checked folder name")
    args = parser.parse_args()
    units = [load_unit(n) for n in (UNITS if args.unit=="all" else (int(args.unit),))]
    if args.folder:
        if len(units)!=1:
            parser.error("--folder requires a single unit")
        print(units[0].folder.name)
        return
    total=0
    for u in units:
        total+=len(u.clips)
        print(f"Unit {u.n}: {len(u.clips)} clips in vocabulary/{u.folder.name}/")
    print(f"{len(units)} units, {total} files, UK {VOICES['uk']}, US {VOICES['us']}", flush=True)
    if args.generate:
        for unit in units:
            asyncio.run(generate(unit))


if __name__ == "__main__":
    main()
