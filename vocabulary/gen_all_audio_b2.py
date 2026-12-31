"""Destination B2. Run --check without network access, or --generate for speech."""
import argparse
import asyncio
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
UNITS = tuple(range(2, 29, 2))
VOICE = "en-GB-SoniaNeural"
# The left side matches the page's audio text. Changes never affect filenames.
SPEECH = {
    "the best at something or doing": "the best at doing something",
    "have or take or get a chance to do": "have a chance to do something. Take a chance. Get a chance",
    "have a chance of doing": "have a chance of doing something",
    "some or little or chance of your doing": "little chance of doing something",
    "the chances of your doing": "the chances of your doing something",
    "mad about or on something or someone or doing": "mad about something. Mad on someone",
    "take pleasure in something or doing": "take pleasure in doing something",
    "gain or get pleasure from something or doing": "gain or get pleasure from doing something",
    "have a talent for something or doing": "have a talent for doing something",
    "take your time doing": "take your time doing something",
    "take time to do": "take time to do something",
    "spend time doing": "spend time doing something",
    "find time to do": "find time to do something",
    "have a good or nice time doing": "have a good or nice time doing something",
    "turn around or away": "turn around. Turn away",
    "take it in turns to do": "take it in turns to do something",
    "your turn to do": "your turn to do something",
    "concentrate on something or doing": "concentrate on doing something",
    "difficult to do": "difficult to do something",
    "find it difficult to do": "find it difficult to do something",
    "fond of something or someone or doing": "fond of someone or something",
    "free to do": "free to do something",
    "interested in something or doing": "interested in doing something",
    "involve something or doing": "involve doing something",
    "involved in something or doing": "involved in doing something",
    "love something or doing": "love doing something",
    "love to do": "love to do something",
    "mean to do": "mean to do something",
    "it or this means something or doing": "this means doing something",
    "prefer to do rather than to do": "prefer to stay rather than go",
    "prefer something or doing to something or doing": "prefer something to something else. Prefer swimming to running",
    "stop something or doing": "stop doing something",
    "stop to do": "stop to do something",
    "stop someone from doing": "stop someone from doing something",
    "make or be sure or certain that": "make sure that. Be certain that",
    "sure or certain to do": "sure or certain to do something",
    "make an attempt at something or doing or to do": "make an attempt at something. Make an attempt to do something",
    "attempt to do": "attempt to do something",
    "in an attempt to do": "in an attempt to do something",
    "be or find or looking for the cause of something": "find the cause of something. Look for the cause of something",
    "experiment with something or doing": "experiment with doing something",
    "cause something to do": "cause something to do something",
    "consider something or doing": "consider doing something",
    "consider it strange, for someone to do": "consider it strange for someone to do something",
    "discuss something or doing with someone": "discuss doing something with someone",
    "intend to do or doing": "intend to do something. Intend doing something",
    "know about something or doing": "know about doing something",
    "look forward to something or doing": "look forward to doing something",
    "manage to do": "manage to do something",
    "plan to do": "plan to do something",
    "possible for someone to do": "possible for someone to do something",
    "find it impossible to do": "find it impossible to do something",
    "result of something or doing": "result of doing something",
    "result in your doing": "result in your doing something",
    "result from something or doing": "result from doing something",
    "result as a result of something": "as a result of something",
    "wonder about something or doing": "wonder about doing something",
    "there's no or some or little difference between": "there's no difference between them. There's little difference between them",
    "be someone's view that": "it's my view that",
    "believe to be": "believe someone to be right",
    "likely to do": "likely to do something",
    "persuade someone to do": "persuade someone to do something",
    "point in doing": "the point in doing something",
    "tell someone about something or doing": "tell someone about doing something",
    "tell someone not to do": "tell someone not to do something",
    "show or give your approval of or for something": "show your approval of something. Give your approval for something",
    "have an argument with someone about something or doing": "have an argument with someone about doing something",
    "have the courage to do": "have the courage to do something",
    "it takes courage to do": "it takes courage to do something",
    "have a dream about something or someone or doing": "have a dream about someone or something",
    "dream of or about doing": "dream of or about doing something",
    "promise to do": "promise to do something",
    "break a or your promise": "break a promise. Break your promise",
    "agree to do": "agree to do something",
    "allow someone to do": "allow someone to do something",
    "approve of something or doing": "approve of doing something",
    "attack someone for something or doing": "attack someone for doing something",
    "ban someone from something or doing": "ban someone from doing something",
    "convince someone to do": "convince someone to do something",
    "force someone into something or doing": "force someone into doing something",
    "object to something or doing": "object to doing something",
    "pretend to do": "pretend to do something",
    "an or one or advantage of something": "one advantage of something",
    "be to blame for something or doing": "be to blame for doing something",
    "get or take the blame for something or doing": "get or take the blame for doing something",
    "blame someone for something or doing": "blame someone for doing something",
    "have the or no intention of doing": "have the or no intention of doing something",
    "a mistake to do": "a mistake to do something",
    "necessary for someone to do": "necessary for someone to do something",
    "in order to do": "in order to do something",
    "give an order to someone to do": "give someone an order to do something",
    "give someone permission to do": "give someone permission to do something",
    "ask someone for permission to do": "ask someone for permission to do something",
    "have or ask for or get permission from someone to do": "get permission from someone to do something. Ask for permission",
    "have or find or think of or work out or come up with or figure out a solution to something": "find a solution to something. Work out a solution. Come up with a solution",
    "accuse someone of something or doing": "accuse someone of doing something",
    "arrest someone for something or doing": "arrest someone for doing something",
    "claim to be or do": "claim to be right. Claim to do something",
    "deny something or doing": "deny doing something",
    "forgive someone for something or doing": "forgive someone for doing something",
    "guilty of something or doing": "guilty of doing something",
    "legal for someone to do": "legal for someone to do something",
    "make someone do": "make someone do something",
    "be made to do": "be made to do something",
    "respect someone for something or doing": "respect someone for doing something",
    "threaten to do": "threaten to do something",
    "come round or to": "come round. Come to",
    "take or get some exercise": "take some exercise. Get some exercise",
    "good for someone to do": "good for someone to do something",
    "in good or bad or poor or health": "in good health. In bad health. In poor health",
    "complain to someone about something or someone doing": "complain to someone about someone doing something",
    "cope with something or doing": "cope with doing something",
    "lead to something or your doing": "lead to something. Lead to your doing something",
    "it is unlikely that": "it is likely that. It is unlikely that",
    "need to do": "need to do something",
    "need doing": "need doing something",
    "tired of something or doing": "tired of doing something",
    "try to do": "try to do something",
    "try something or someone or doing": "try someone or something",
    "try and do": "try and do something",
    "worry about something or someone doing": "worry about someone doing something",
    "worried about or by": "worried about something. Worried by something",
    "worth something or doing": "worth doing something",
    "go round or come round": "go round. Come round",
    "a good or great or cook": "a good cook. A great cook",
    "cook a meal or chicken or": "cook a meal. Cook chicken",
    "feed an animal or": "feed an animal",
    "make or take or keep a note of something": "make a note of something. Take note of something. Keep a note of something",
    "choose to do": "choose to do something",
    "offer to do": "offer to do something",
    "remember to do": "remember to do something",
    "remember something or someone or doing": "remember someone or something",
    "suggest something or doing to someone": "suggest doing something to someone",
    "tend to do": "tend to do something",
    "wait for something to do": "wait for something to happen",
    "willing to do": "willing to do something",
    "have or take a break from something or doing": "have or take a break from doing something",
    "have a discussion with someone about or on something or doing": "have a discussion with someone about or on doing something",
    "take or do or have or pass or fail an exam": "take an exam. Pass an exam. Fail an exam",
    "sit for an exam": "sit an exam. Sit for an exam",
    "have a lot to learn about something or doing": "have a lot to learn about doing something",
    "learn how to do": "learn how to do something",
    "learn a or your lesson": "learn a lesson. Learn your lesson",
    "make up your mind about something or doing": "make up your mind about doing something",
    "in two minds about something or doing": "in two minds about doing something",
    "change your mind about something or doing": "change your mind about doing something",
    "not mind if": "would you mind if",
    "give or express your or an opinion of or about something or doing": "give your opinion of something. Express an opinion about something",
    "hold or have an opinion of or about something or doing": "hold an opinion about something. Have an opinion of something",
    "pass an exam or test or": "pass an exam. Pass a test",
    "pass a building or": "pass a building",
    "see or take someone's point about something or doing": "see or take someone's point about doing something",
    "see the point in or of something or doing": "see the point in or of doing something",
    "there's no point in something or doing": "there's no point in doing something",
    "make a point of doing": "make a point of doing something",
    "it makes sense to do": "it makes sense to do something",
    "sense of humour or taste or sight or": "sense of humour. Sense of taste. Sense of sight",
    "able to do": "able to do something",
    "admire someone for something or doing": "admire someone for doing something",
    "boast of or about something or doing to someone": "boast of or about doing something to someone",
    "capable of doing": "capable of doing something",
    "congratulate someone on something or doing": "congratulate someone on doing something",
    "fail to do": "fail to do something",
    "hope to do": "hope to do something",
    "learn about something or doing": "learn about doing something",
    "learn to do": "learn to do something",
    "similar to something or someone or doing": "similar to someone or something",
    "succeed in something or doing": "succeed in doing something",
    "suitable for something or doing": "suitable for doing something",
    "suitable to do": "suitable to do something",
    "on the ground or first or second or floor": "on the ground floor. On the first floor. On the second floor",
    "make or cause a fuss about something or doing": "make or cause a fuss about doing something",
    "take a long time to do": "take a long time to do something",
    "long to do": "long to do something",
    "long for something to do": "long for something. Long for something to happen",
    "have or take the responsibility for something or doing": "have or take the responsibility for doing something",
    "except for something or doing": "except for doing something",
    "expect something or someone to do": "expect something. Expect someone to do something",
    "famous for something or doing": "famous for doing something",
    "hard to do": "hard to do something",
    "hard doing": "hard doing something",
    "prevent someone from doing": "prevent someone from doing something",
    "warn someone about or against something or doing": "warn someone about or against doing something",
    "warn someone not to do": "warn someone not to do something",
    "in large or small or amounts": "in large amounts. In small amounts",
    "take charge of something or doing": "take charge of doing something",
    "in charge of something or doing": "in charge of doing something",
    "have enough something to do": "have enough money to travel",
    "make or earn or win or spend a fortune": "make a fortune. Earn a fortune. Win a fortune. Spend a fortune",
    "a wage or price increase": "a wage increase. A price increase",
    "make or earn or win or save or have money": "make money. Earn money. Win money. Save money. Have money",
    "spend money on something or doing": "spend money on doing something",
    "notice someone doing or do": "notice someone doing something. Notice someone do something",
    "afford to do": "afford to do something",
    "argue about something or doing": "argue about doing something",
    "beg someone to do": "beg someone to do something",
    "charge someone for something or doing": "charge someone for doing something",
    "forget to do": "forget to do something",
    "forget doing": "forget doing something",
    "forget about something or doing": "forget about doing something",
    "pay someone for something or doing": "pay someone for doing something",
    "profit from something or doing": "profit from doing something",
    "save someone from something or doing": "save someone from doing something",
    "spend something on something or someone or doing": "spend something on someone or something",
    "have or be fun": "have fun. Be fun",
    "joke about something or doing": "joke about doing something",
    "tell or make or hear or get or understand a joke": "tell a joke. Make a joke. Hear a joke. Get a joke. Understand a joke",
    "take part in something or doing": "take part in doing something",
    "have a part in a play,": "have a part in a play",
    "dinner or birthday or party": "dinner party. Birthday party",
    "TV or radio or quiz or game show": "TV show. Radio show. Quiz show. Game show",
    "in a low or deep or high or voice": "in a low voice. In a deep voice. In a high voice",
    "apologise to someone for something or doing": "apologise to someone for doing something",
    "avoid something or someone or doing": "avoid someone or something",
    "bound to do": "bound to do something",
    "deserve something or to do": "deserve something or to do something",
    "enjoy something or doing": "enjoy doing something",
    "happy about something or doing": "happy about doing something",
    "instead of something or doing": "instead of doing something",
    "like something or doing": "like doing something",
    "like to do": "like to do something",
    "be like something or doing": "be like doing something",
    "be like someone to do": "it's just like him to do that",
    "prove to do": "prove to be right",
    "supposed to do": "supposed to do something",
    "talented at something or doing": "talented at doing something",
    "show around": "show someone around",
    "follow an or someone's example": "follow an example. Follow someone's example",
    "fashion model or show": "fashion model. Fashion show",
    "put on or apply or wear or take off make-up": "put on make-up. Apply make-up. Wear make-up. Take off make-up",
    "have a tendency to do": "have a tendency to do something",
    "advise someone to do": "advise someone to do something",
    "advise someone against something or doing": "advise someone against doing something",
    "anxious about something or doing": "anxious about doing something",
    "anxious to do": "anxious to do something",
    "criticise someone for something or doing": "criticise someone for doing something",
    "insist on something or doing": "insist on doing something",
    "prepare to do": "prepare to do something",
    "proud of something or someone or doing": "proud of someone or something",
    "proud to do": "proud to do something",
    "use something for something or doing": "use something for doing something",
    "use something to do": "use something to do something",
    "useful for something or doing": "useful for doing something",
    "see through to": "see something through to the end",
    "in agreement on or about or with something": "in agreement with someone. In agreement about something",
    "make an arrangement with or for someone to do": "make an arrangement with or for someone to do something",
    "have an arrangement with someone to do": "have an arrangement with someone to do something",
    "the other or next day": "the other day. The next day",
    "have a duty to someone or to do": "have a duty to someone. Have a duty to do something",
    "make an effort to do": "make an effort to do something",
    "put effort into something or doing": "put effort into doing something",
    "have or gain or get experience in or of something or doing": "have or gain or get experience in or of doing something",
    "experienced in or at something or doing": "experienced in or at doing something",
    "have or take or express an interest in something or doing": "have or take or express an interest in doing something",
    "in your interest to do": "in your interest to do something",
    "begin doing or to do or something": "begin doing something. Begin to do something",
    "begin by doing": "begin by doing something",
    "good at something or doing": "good at doing something",
    "responsible for something or doing": "responsible for doing something",
    "specialise in something or doing": "specialise in doing something",
    "train to do": "train to do something"
}


@dataclass
class Unit:
    n: int
    page: Path
    folder: Path
    clips: dict[str, str]


def slug(key):
    # Same normalisation as Snug.speak in the standalone and shared players.
    return re.sub("[^a-z0-9]+", "_", key.lower()).strip("_")


def load_unit(n):
    page = HERE / f"DB2U{n}voc.html"
    html = page.read_text(encoding="utf-8-sig")
    raw = html.split('id="unit-data">', 1)[1].split("</script>", 1)[0]
    cfg = json.loads(raw)
    if len(re.findall(r'data-audio="(?:pending|ready)"', html)) != 1:
        raise ValueError(f"{page.name}: audio switch missing or ambiguous")
    directory = cfg["audioDir"]
    if directory not in {f"audioB2U{n}/", f"audio-b2-{n}/"}:
        raise ValueError(f"{page.name}: unexpected B2 folder {directory!r}")
    folder = HERE / directory
    if folder.is_symlink() or page.is_symlink():
        raise ValueError(f"Unexpected link in Unit {n}")
    clips = {}

    def add(key, spoken):
        name = slug(key)
        text = SPEECH.get(spoken, spoken).strip()
        if not name or not text or "|" in key or len(name)>240:
            raise ValueError(f"Unit {n}: invalid clip {key!r}")
        if re.search(r"\b(?:sb|sth|swh|etc)\b|[/()\[\]]|\bor$|,\s*$", text, re.I):
            raise ValueError(f"Unit {n}: expand shorthand in {text!r}")
        if clips.setdefault(name, text) != text:
            raise ValueError(f"Unit {n}: conflicting pronunciations for {name}")

    for row in cfg["entries"]:
        add(row["w"], row["audio"])
    for family in cfg["families"]:
        add(family["base"], family["base"])
        for form in family["forms"]:
            add(form["w"], form["w"])
    if not clips:
        raise ValueError(f"Unit {n}: empty plan")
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
    new = old.replace(b'data-audio="pending"', b'data-audio="ready"', 1)
    if old != new:
        temp = unit.page.with_suffix(".html.part")
        temp.write_bytes(new)
        temp.replace(unit.page)


async def generate(unit):
    import edge_tts
    unit.folder.mkdir(exist_ok=True)
    total = len(unit.clips)
    saved = 0
    for i, (name, speech) in enumerate(unit.clips.items(), 1):
        output = unit.folder / (name + ".mp3")
        if valid(output):
            continue
        tmp = output.with_suffix(".mp3.part")
        if tmp.is_symlink() or output.is_symlink():
            raise ValueError(f"Unexpected file link for {name}")
        for attempt in range(5):
            try:
                request = edge_tts.Communicate(speech, VOICE)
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
    print(f"{len(units)} units, {total} files, voice {VOICE}", flush=True)
    if args.generate:
        for unit in units:
            asyncio.run(generate(unit))


if __name__ == "__main__":
    main()
