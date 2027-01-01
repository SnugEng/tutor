"""Repair vocabulary audio in-place, with the original Edge voices and existing paths.

Run from repository: python vocabulary/repair_vocabulary_audio.py --check
Then: python vocabulary/repair_vocabulary_audio.py --unit B2-2
No audio is embedded in HTML. Only selected recordings, a small ledger and
audio bindings are updated. Successful files can be resumed safely.
"""
import argparse
import asyncio
from array import array
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from gen_all_audio_b2 import valid

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
MANIFEST = Path(__file__).with_name('audio_repair_plan.json')
VERSION = '2027-01-voice-fix-1'
SPLIT = {'B1-18':['decrease','experiment'],'B1-24':['protest'],
         'B2-12':['suspect'],'B2-22':['refund']}
SR = 24000

def digest(data):
    return hashlib.sha256(data).hexdigest()

def write_atomic(path, data):
    if path.is_symlink():
        raise ValueError(f'Unexpected symlink: {path}')
    temp = path.with_name(path.name + '.repair-tmp')
    if temp.is_symlink():
        raise ValueError(f'Unexpected symlink: {temp}')
    temp.write_bytes(data)
    temp.replace(path)

def words(s):
    return re.findall(r"[a-z0-9]+(?:['’-][a-z0-9]+)*", s.lower())

def ffmpeg(args, data):
    return subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin',*args],
                          input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True, timeout=30).stdout

def decode(mp3):
    wav = ffmpeg(['-f','mp3','-i','pipe:0','-ar',str(SR),'-ac','1','-f','s16le','pipe:1'],mp3)
    samples=array('h')
    samples.frombytes(wav)
    if sys.byteorder!='little':
        samples.byteswap()
    if not samples or max(map(abs,samples))<100:
        raise ValueError('Silent or empty TTS response')
    return samples

def encode(samples):
    if sys.byteorder!='little':
        samples=array('h',samples)
        samples.byteswap()
    return ffmpeg(['-f','s16le','-ar',str(SR),'-ac','1','-i','pipe:0',
                   '-codec:a','libmp3lame','-b:a','48k','-write_xing','0',
                   '-id3v2_version','0','-f','mp3','pipe:1'],samples.tobytes())

def trim_silence(samples, pad=0.045):
    """Remove excess outer silence, leaving a small cushion at both ends."""
    hop=120
    peak=max(map(abs,samples))
    if peak<100:raise ValueError('Speech missing')
    limit=max(35, peak*0.004)
    nonquiet=[i for i in range(0,len(samples),hop) if max(map(abs,samples[i:i+hop]))>limit]
    if not nonquiet:raise ValueError('Speech missing')
    first=max(0,nonquiet[0]-int(SR*pad))
    last=min(len(samples),nonquiet[-1]+hop+int(SR*pad))
    return samples[first:last]

def select(samples, boundaries, part):
    """Use the service's word offsets to remove disambiguating context.

    The crop is kept within neighbouring word timing windows. The text
    sent for synthesis and the word-boundary transcript must match before
    anything is written to the target recording.
    """
    target=words(part['keep'])
    tokens=[]
    for b in boundaries:
        for token in words(b['text']):
            tokens.append((token,int(b['offset']),int(b['duration'])))
    sequence=[t[0] for t in tokens]
    indices=[i for i in range(len(sequence)-len(target)+1) if sequence[i:i+len(target)]==target]
    if len(indices)!=1 or sequence!=words(part['speak']):
        raise ValueError(f'Word alignment mismatch for {part["speak"]!r}: {sequence!r}')
    i=indices[0]; j=i+len(target)-1
    first=tokens[i][1]
    end=tokens[j][1]+tokens[j][2]
    # Offsets and durations are 100-ns ticks. The decoded MP3 has a
    # small codec delay; protect the onset using at most 18 ms margin.
    if i:
        prev_end=tokens[i-1][1]+tokens[i-1][2]
        start=max(first-180_000,min(first,prev_end))
    else:start=0
    if j+1<len(tokens):
        stop=min(end+260_000,tokens[j+1][1])
    else:
        stop=len(samples)*10_000_000//SR
    a=max(0,round(start*SR/10_000_000))
    z=min(len(samples),round(stop*SR/10_000_000))
    if z-a<SR*0.09 or first>=len(samples)*10_000_000//SR:
        raise ValueError('Invalid word timestamps')
    out=trim_silence(samples[a:z])
    if len(out)<SR*0.075:raise ValueError('Too little speech in selected word')
    return out

async def synth(part, voice):
    import edge_tts
    request=edge_tts.Communicate(part['speak'],voice,boundary='WordBoundary')
    raw=bytearray(); marks=[]
    async for chunk in request.stream():
        if chunk['type']=='audio':raw.extend(chunk['data'])
        elif chunk['type']=='WordBoundary':marks.append(chunk)
    speech=decode(bytes(raw))
    return select(speech,marks,part) if 'keep' in part else trim_silence(speech)

async def render(dest, spec):
    samples=array('h')
    for part in spec['parts']:
        segment=await asyncio.wait_for(synth(part,spec['voice']),timeout=65)
        # 0.26 seconds between the alternatives, 75 ms at either edge.
        if samples:samples.extend(array('h',[0])*int(SR*0.26))
        else:samples.extend(array('h',[0])*int(SR*0.075))
        samples.extend(segment)
    samples.extend(array('h',[0])*int(SR*0.075))
    out=encode(samples)
    write_atomic(dest,out)
    if not valid(dest):raise ValueError('Incomplete MP3 output')
    return out

def replace_once(text,a,b):
    if text.count(a)!=1:
        raise ValueError(f'Unsupported trainer template: {a!r} ({text.count(a)} matches)')
    return text.replace(a,b,1)

def safe_replace(text,a,b):
    if a not in text:raise ValueError(f'Unsupported audio binding: {a!r}')
    return text.replace(a,b)

def b1_shared(data):
    marker='/* vocabulary-pronunciation-v3 */'
    s=data.decode('utf-8')
    if marker in s:return data
    # Restrict modifications to audio code and the vocabulary function.
    s=replace_once(s,"let current = null, audioDir = '', seq = 0, settleCurrent = null;",
                   "let current = null, audioDir = '', seq = 0, settleCurrent = null, pronunciationRev = '';")
    s=replace_once(s,"const a = new Audio(audioDir + slug(list[i]) + '.mp3');",
                   "const a = new Audio(audioDir + slug(list[i]) + '.mp3' + (pronunciationRev ? '?pron=' + pronunciationRev : ''));")
    s=replace_once(s,"audioDir = opts.audioDir || '';",
                   "audioDir = opts.audioDir || ''; pronunciationRev = opts.pronunciationRev || '';")
    start=s.index('Snug.vocab = function (cfg) {')
    stop=s.index('Snug.verbs = function (cfg) {',start)
    t=s[start:stop]
    t=replace_once(t,"const DATA = cfg.data || [], WORD_FORM_DATA = cfg.wordForms || [];",
        "const DATA = cfg.data || [], WORD_FORM_DATA = cfg.wordForms || [];\n    "+marker+
        "\n    const voiceKey = d => d?.pos === 'v' && (cfg.pronunciationSplit || []).includes(d.w) ? d.w + ' verb' : d?.w;")
    for a,b in [
        ("Snug.init({ audioDir: UNIT.audioDir });","Snug.init({ audioDir: UNIT.audioDir, pronunciationRev: cfg.pronunciationRev });"),
        ("speakBtn(d.w)","speakBtn(voiceKey(d))"),
        ("sayFront: d => d.w","sayFront: d => voiceKey(d)"),
        ('data-say="${esc(d.w)}"','data-say="${esc(voiceKey(d))}"'),
        ("say: d.w","say: voiceKey(d)"),
        ("Snug.speak(d.w,","Snug.speak(voiceKey(d),"),
        ("tileSay: w => w","tileSay: w => voiceKey(set.find(d => d.w === w)) || w"),
        ("const unique = [...new Map(DATA.map(d => [d.w, d])).values()];",
         "const unique = [...new Map(DATA.map(d => [voiceKey(d), d])).values()];"),
    ]: t=safe_replace(t,a,b)
    # A matched round may not contain two identical spellings, even
    # though listening/dictation may now practise the two sounds.
    return (s[:start]+t+s[stop:]).encode('utf-8')

def b1_page(data, label):
    s=data.decode('utf-8')
    if 'pronunciationRev: "3"' in s:return data
    s=replace_once(s,'Snug.vocab({','Snug.vocab({\n  pronunciationRev: "3",\n  pronunciationSplit: '+json.dumps(SPLIT.get(label,[]))+',')
    # Cache bust shared JS; retain the relative path and all existing styles.
    s=replace_once(s,'../assets/snug.js"', '../assets/snug.js?pron=3"')
    return s.encode('utf-8')

def b2_page(data,label):
    s=data.decode('utf-8')
    if '/* vocabulary-pronunciation-v3 */' not in s:
        s=replace_once(s,"const a = new Audio(audioDir + slug(list[i]) + '.mp3');",
          "/* vocabulary-pronunciation-v3 */ const a = new Audio(audioDir + slug(list[i]) + '.mp3?pron=3');")
    if label in SPLIT and '/* pronunciation-split-v3 */' not in s:
        declaration="const sound = w => audio ? Snug.speakBtn(w) : '';"
        voice="const voiceKey = d => d?.pos==='v' && "+json.dumps(SPLIT[label])+".includes(d.w) ? d.w+' verb' : d?.w;"
        s=replace_once(s,declaration,declaration+"\n  /* pronunciation-split-v3 */ "+voice)
        for a,b in [
            ('sound(d.w)','sound(voiceKey(d))'),
            ("sayFront:d=>d.cat==='forms'?'':d.w","sayFront:d=>d.cat==='forms'?'':voiceKey(d)"),
            ("data-say=\"'+esc(d.w)+","data-say=\"'+esc(voiceKey(d))+"),
            ('say=d.w)=>','say=voiceKey(d))=>'),
            ('d.sentence:d.w,d.w,false','d.sentence:d.w,voiceKey(d),false'),
            ('d.def,d.w)))','d.def,voiceKey(d))))'),
            ('tileSay:w=>w','tileSay:w=>voiceKey(set.find(d=>d.w===w))||w'),
            ('say:d.w','say:voiceKey(d)'),
            ('Snug.speak(d.w,','Snug.speak(voiceKey(d),'),
            ('d.review,d.w);','d.review,voiceKey(d));'),
        ]:s=safe_replace(s,a,b)
        # Keep distinct senses for listening, while matching remains by spelling.
        s=replace_once(s,'sample(unique(meanings).filter', 'sample([...new Map(meanings.map(d=>[voiceKey(d),d])).values()].filter')
    return s.encode('utf-8')

def load_manifest():
    data=json.loads(MANIFEST.read_text(encoding='utf-8'))
    for label,unit in data.items():
        m=re.fullmatch(r'(B1|B2|UKUS)-(\d+)',label)
        if not m:raise ValueError(f'Unexpected unit: {label}')
        n=int(m[2])
        expected={f'audio{n}'} if m[1]=='B1' else {f'audioB2U{n}',f'audio-b2-{n}'}
        if unit['folder'] not in expected:raise ValueError('Wrong unit audio directory')
        for k,sp in unit['clips'].items():
            if not re.fullmatch(r'[a-z0-9_]+',k):raise ValueError('Unsafe clip name')
            if sp['voice'] not in ('en-GB-SoniaNeural','en-US-JennyNeural'):raise ValueError('Wrong voice')
            if label.startswith('UKUS') and (k.startswith('ukus_us_')!=(sp['voice']=='en-US-JennyNeural')):
                raise ValueError('Wrong regional voice')
            for p in sp['parts']:
                if not p['speak'].strip():raise ValueError('Empty speech')
                if 'keep' in p:
                    a,b=words(p['speak']),words(p['keep'])
                    if sum(a[i:i+len(b)]==b for i in range(len(a)))!=1:raise ValueError('Ambiguous crop')
    return data

def paths(label,unit):
    kind,n=label.split('-')
    page=HERE/f'DB{1 if kind=="B1" else 2}U{n}voc.html'
    folder=HERE/unit['folder']
    if folder.is_symlink() or page.is_symlink():raise ValueError('Unexpected path link')
    if not page.is_file():raise ValueError(f'Trainer not found: {page}')
    # Compute migrations before requesting any speech.
    patches={}
    if kind=='B1':
        js=REPO/'assets'/'snug.js'
        if js.is_symlink():raise ValueError('Unexpected shared-script link')
        patches[js]=b1_shared(js.read_bytes())
        patches[page]=b1_page(page.read_bytes(),label)
    else:patches[page]=b2_page(page.read_bytes(),label)
    return folder,patches

def fingerprint(spec):
    return digest(json.dumps({'version':VERSION,'parts':spec['parts'],'voice':spec['voice']},
                             sort_keys=True).encode())

def load_state(folder):
    state_path=folder/'audio-pronunciation-fixes.json'
    if state_path.is_symlink():raise ValueError('Unexpected ledger link')
    return state_path,json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}

def completed(dest,spec,state):
    record=state.get(dest.stem,{})
    return (valid(dest) and record.get('plan')==fingerprint(spec)
            and record.get('sha256')==digest(dest.read_bytes()))

async def repair(label,unit):
    folder,patches=paths(label,unit)
    folder.mkdir(exist_ok=True)
    state_path,state=load_state(folder)
    total=len(unit['clips']);done=0
    for i,(k,spec) in enumerate(unit['clips'].items(),1):
        output=folder/(k+'.mp3')
        if output.is_symlink():raise ValueError('Unexpected clip link')
        if completed(output,spec,state):
            print(f'{label} {i}/{total}: already repaired {k}',flush=True)
            continue
        tmp=folder/(k+'.repair.mp3')
        if tmp.is_symlink():raise ValueError('Unexpected temporary clip link')
        for attempt in range(4):
            try:
                raw=await render(tmp,spec)
                if spec.get('old_sha256')==digest(raw):
                    raise ValueError('Recording is byte-identical to the original')
                tmp.replace(output)
                state[k]={'plan':fingerprint(spec),'sha256':digest(raw)}
                write_atomic(state_path,(json.dumps(state,indent=2,sort_keys=True)+'\n').encode())
                done+=1
                print(f'{label} {i}/{total}: repaired {k}',flush=True)
                break
            except Exception as exc:
                tmp.unlink(missing_ok=True)
                print(f'{label} {k} attempt {attempt+1}: {type(exc).__name__}: {exc}',flush=True)
                if attempt==3:raise
                await asyncio.sleep(3*2**attempt)
        await asyncio.sleep(.2)
    if not all(completed(folder/(k+'.mp3'),spec,state) for k,spec in unit['clips'].items()):
        raise RuntimeError('Not all recordings passed repair validation')
    # Only switch the sense-specific buttons after their files exist.
    for p,data in patches.items():
        if p.read_bytes()!=data:write_atomic(p,data)
    print(f'{label}: {done} replaced, {total-done} already repaired',flush=True)

def main():
    data=load_manifest()
    scopes=['all','B1','B2','UKUS',*data]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--unit',choices=scopes,default='all')
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--check',action='store_true')
    modes.add_argument('--list',action='store_true')
    modes.add_argument('--generate',action='store_true')
    args=parser.parse_args()
    selected=[(k,v) for k,v in data.items() if args.unit in ('all',k,k.split('-')[0]) or (args.unit=='B2' and k.startswith('UKUS-'))]
    if args.list:
        for k,v in selected: print(k,v['folder'])
        return
    if args.generate and not shutil.which('ffmpeg'):
        parser.error('FFmpeg is required for contextual word extraction')
    for k,v in selected:
        folder,_=paths(k,v)
        _,state=load_state(folder)
        count=sum(not completed(folder/(clip+'.mp3'),s,state) for clip,s in v['clips'].items())
        print(f'{k}: {count} of {len(v["clips"])} recordings need repair',flush=True)
        if args.generate:asyncio.run(repair(k,v))

if __name__=='__main__':main()


