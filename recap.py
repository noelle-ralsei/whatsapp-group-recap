#!/usr/bin/env python3
"""WhatsApp group recap. Usage: python recap.py chat.zip [--year 2026]
Needs: pip install playwright, playwright install chromium, ffmpeg, plus font.ttf and track.mp3 beside this file.
Optional: pics/<Name>.jpg|png"""
import argparse, base64, re, shutil, statistics, subprocess, zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
FPS, SECONDS = 30, 3.5
LINE = re.compile(r"^\[?(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4}),? (\d{1,2})[:.](\d\d)"
                  r"(?:[:.](\d\d))? ?([AaPp]\.?[Mm]\.?)?(?:\]| -) (.*)$")
EMOJI = re.compile("(?:[\U0001F1E6-\U0001F1FF]{2}|[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50]"
                   "[\uFE0F\U0001F3FB-\U0001F3FF]*(?:\u200D[\U0001F300-\U0001FAFF\u2600-\u27BF]"
                   "[\uFE0F\U0001F3FB-\U0001F3FF]*)*)")
MEDIA = re.compile(r"<Media omitted>|(image|video|GIF) omitted|\(file attached\)|<attached: ", re.I)
NOT_PHOTO = re.compile(r"\.(opus|m4a|mp3|pdf|docx?|vcf|webp)\b|STICKER|AUDIO", re.I)
STOP = set("""the a an and or but is am are was were be to of in on at for it this that i you he she
we they me my your u ur im its so not no yes ok okay do did does have has had will can just with if
as from what how when why who there here all get got lol haha da na ah oh""".split())

def read_chat(path):
    with zipfile.ZipFile(path) as z:
        texts = [i for i in z.infolist() if i.filename.lower().endswith(".txt")]
        if not texts:
            raise SystemExit("No chat text file in that zip.")
        best = max(texts, key=lambda i: ("chat" in i.filename.lower(), i.file_size))
        return z.read(best).decode("utf-8-sig", "replace").splitlines()

def parse(lines):
    rows, current = [], None
    for raw in lines:
        raw = raw.replace("\u202f", " ").replace("\xa0", " ")
        m = LINE.match(raw.lstrip("\u200e\u200f"))
        if not m:
            if current: current[2] += "\n" + raw
            continue
        current = None
        rest = m.group(8)
        if ": " not in rest:
            continue                      # system notice
        name, text = rest.split(": ", 1)
        if text.startswith("\u200e") and not MEDIA.search(text):
            continue                      # iOS system notice
        current = [m.groups()[:7], name, text]
        rows.append(current)
    month_first = any(int(r[0][1]) > 12 for r in rows)
    out = []
    for (a, b, y, hh, mm, ss, ap), name, text in rows:
        day, month = (int(b), int(a)) if month_first else (int(a), int(b))
        hour = int(hh)
        if ap: hour = hour % 12 + (12 if ap[0].lower() == "p" else 0)
        when = datetime(int(y) + (2000 if len(y) == 2 else 0), month, day, hour, int(mm), int(ss or 0))
        clean = re.sub("[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", text)
        clean = clean.replace("<This message was edited>", "").strip()
        if clean.rstrip(".") in ("This message was deleted", "You deleted this message"):
            continue
        out.append((when, re.sub("[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", name).strip(), clean))
    return out

def ask_names(senders):
    group = input("Group name: ").strip() or "Our Group"
    names = {}
    for s in senders:
        typed = input(f"Name for {s} (Enter to keep): ").strip()
        digits = re.sub(r"\D", "", s)
        masked = f"...{digits[-4:]}" if re.fullmatch(r"\+[\d ()-]+", s) else s
        names[s] = typed or masked
    return group, names

def analyse(msgs):
    count, media, emojis, oneword = Counter(), Counter(), Counter(), Counter()
    words, emoji_all, replies, phrases = Counter(), Counter(), defaultdict(list), defaultdict(Counter)
    total_words, previous = 0, None
    for when, who, text in msgs:
        count[who] += 1
        if previous and previous[1] != who:
            gap = (when - previous[0]).total_seconds()
            if 0 <= gap <= 1800: replies[who].append(gap)
        previous = (when, who)
        if MEDIA.search(text):
            if not NOT_PHOTO.search(text): media[who] += 1
            text = "\n".join(l for l in text.split("\n") if not MEDIA.search(l))  # keep captions
        text = re.sub(r"https?://\S+|@\S+", "", text).strip()
        if not text: continue
        found = EMOJI.findall(text)
        emoji_all.update(found)
        emojis[who] += len(found)
        tokens = [t for t in EMOJI.sub(" ", text).split() if any(c.isalnum() for c in t)]
        total_words += len(tokens)
        words.update(w for w in (t.strip(".,!?\"'()*_~:;").lower() for t in tokens)
                     if len(w) > 1 and w not in STOP and not w.isdigit())
        if len(tokens) == 1: oneword[who] += 1
        elif tokens: phrases[who][" ".join(tokens).lower()] += 1
    return locals()

def cards(msgs, group, names, year):
    s = analyse(msgs)
    count, total = s["count"], len(msgs)
    floor = min(20, max(count.values()))
    busiest = lambda key: Counter(key(m[0]) for m in msgs).most_common(1)[0][0]
    out = [(f"{group}", f"{year} Wrapped", None),
           ("Just for fun", "Don't take the awards personally!", None),
           ("Messages sent", total, None), ("Words typed", s["total_words"], None),
           ("Busiest month", busiest(lambda d: d.strftime("%B")), None),
           ("Busiest day", busiest(lambda d: d.strftime("%d %B")), None),
           ("Busiest hour", busiest(lambda d: f"{d.hour:02}:00"), None),
           ("Most active weekday", busiest(lambda d: d.strftime("%A")), None)]
    if s["words"]: out.append(("Favourite word", s["words"].most_common(1)[0][0], None))
    if s["emoji_all"]: out.append(("Top emoji", ("emoji", s["emoji_all"].most_common(1)[0][0]), None))

    def award(title, scores, note, best=max):
        if scores:
            who = best(scores, key=scores.get)
            out.append((title, names[who], (who, note(scores[who], who))))

    award("Most Chatative Member", count, lambda v, w: f"{v:,} messages")
    fast = {w: statistics.median(g) for w, g in s["replies"].items() if len(g) >= min(10, floor)}
    award("The Speedrunner", fast, lambda v, w: "replies within a minute" if v < 60
          else f"typical reply: {v / 60:.1f} min", min)
    rate = {w: s["emojis"][w] / n for w, n in count.items() if n >= floor and s["emojis"][w]}
    award("The Emoji Addict", rate, lambda v, w: f"{v:.1f} emojis per message")
    award("The Media Dealer", s["media"], lambda v, w: f"{v:,} photos, videos and GIFs")
    award("The One-Word Wonder", s["oneword"], lambda v, w: f"{v:,} one-word messages")
    repeats = {w: sum(n - 1 for n in p.values()) for w, p in s["phrases"].items()}
    repeats = {w: n for w, n in repeats.items() if n}
    award("The NPC", repeats, lambda v, w: f'"{s["phrases"][w].most_common(1)[0][0][:30]}"')

    late = sum(m[0].hour < 5 for m in msgs) / total
    game = ("Among Us" if late > .15 else
            "Pictionary" if sum(s["media"].values()) / total > .2 else
            "The Sims" if sum(s["emojis"].values()) / total > .5 else
            "a boss fight" if max(count.values()) / total > .4 else "Mario Kart")
    out += [("If your group was a game, it would be", game, None),
            ("Your turn", "Make your own group recap!", None),
            ("No server", "Nothing is uploaded.\nIt all happens on your computer.", None),
            ("Free and open source",
             "github.com/\nnoelle-ralsei/\nwhatsapp-group-recap", None)]
    return out

PAGE = """<!doctype html><meta charset="utf-8"><style>
@font-face{font-family:recap;src:url(FONT)}
body{margin:0;width:1080px;height:1920px;overflow:hidden;color:#fff;text-align:center;
 font-family:recap,sans-serif;transition:none}
#title,#value,#note,#pic{position:absolute;left:60px;width:960px;white-space:pre;
 animation:pop .7s cubic-bezier(.2,1.6,.4,1) both}
#title{top:400px;font-size:68px}
#value{top:880px;font-size:130px;line-height:1.3;animation-delay:.25s}
#note{top:1400px;font-size:54px;animation-delay:.6s}
#pic{top:560px;left:310px;width:460px;height:460px;border-radius:50%;border:12px solid #fff;
 overflow:hidden;background:#111827;font-size:170px;line-height:460px}
#pic img{width:100%;height:100%;object-fit:cover}
.person #value{top:1140px;font-size:100px}
svg{position:absolute;fill:none;stroke:#fde047;stroke-width:7;stroke-linecap:round;
 stroke-linejoin:round;animation:wobble 1.4s ease-in-out infinite alternate}
svg path{stroke-dasharray:1;animation:draw 1s ease-out both}
i{position:absolute;width:18px;height:40px;border-radius:9px;animation:fall 3.5s linear both}
@keyframes pop{from{opacity:0;transform:translateY(90px) scale(.6)}}
@keyframes draw{from{stroke-dashoffset:1}}
@keyframes wobble{from{transform:rotate(-7deg)}to{transform:rotate(7deg) scale(1.08)}}
@keyframes fall{to{transform:translateY(2100px) rotate(720deg)}}
#kick{position:absolute;top:250px;left:90px;width:900px;font-size:46px;opacity:.85;animation:pop .5s both}
#bar{position:absolute;top:50px;left:40px;width:1000px;display:flex;gap:8px}
#bar b{flex:1;height:10px;border-radius:5px;background:currentColor;opacity:.3}#bar b.on{opacity:1}
.m{position:absolute;font-size:170px;animation:bob .9s ease-in-out infinite alternate}
@keyframes bob{from{transform:translateY(-25px) rotate(-12deg)}to{transform:translateY(25px) rotate(12deg)}}
@keyframes left{from{transform:translateX(-1100px) rotate(-20deg)}}
@keyframes stamp{from{opacity:0;transform:scale(4) rotate(30deg)}}
@keyframes flip{from{transform:rotateX(90deg)}}
@keyframes drop{from{transform:translateY(-1300px)}}
@keyframes spin{from{transform:scale(0) rotate(-720deg)}}
</style><body><div id="bar"></div><div id="kick"></div><div id="title"></div><div id="pic"></div><div id="value"></div><div id="note"></div>
<script>
const shapes={
 star:"M50 5L61 38L96 38L68 59L79 93L50 72L21 93L32 59L4 38L39 38Z",
 heart:"M50 88C-20 40 20-5 50 28C80-5 120 40 50 88Z",
 squiggle:"M5 50Q20 10 35 50T65 50T95 50",
 spiral:"M50 50c8-8 18 8 0 14s-30-18-8-30s50 8 34 34s-60 30-66-8",
 arrow:"M8 85C20 30 55 15 88 22M68 8L90 22L72 42",
 bolt:"M58 4L22 56H48L40 96L80 40H52Z"};
const spots=[[60,120,170],[830,160,190],[40,700,120],[920,760,110],[90,1600,200],[790,1580,180],[440,1700,180]];
spots.forEach(([x,y,z],k)=>{const d=Object.values(shapes)[k%6];
 document.body.insertAdjacentHTML("beforeend",`<svg viewBox="-5 -5 110 110" width="${z}" height="${z}"
  style="left:${x}px;top:${y}px;animation-delay:${-k*.3}s"><path pathLength="1" d="${d}"
  style="animation-delay:${k*.12}s"/></svg>`)});
document.body.insertAdjacentHTML("beforeend",`<svg id="line" viewBox="0 0 600 60" width="600" height="60"
 style="left:240px;animation:none"><path pathLength="1" style="animation-delay:.8s"
 d="M10 35Q150 5 300 30T590 22M60 50Q300 30 540 45"/></svg>`);
for(let k=0;k<30;k++){const c=document.createElement("i");
 c.style.cssText=`left:${k*137%1080}px;top:${-60-k*53%500}px;opacity:.55;animation-delay:${k%7*.1}s;
 background:${["#fde047","#67e8f9","#f9a8d4","#86efac"][k%4]}`;document.body.append(c)}
const $=id=>document.getElementById(id);
let number=null;
function fit(e){e.style.fontSize="";let s=parseFloat(getComputedStyle(e).fontSize);
 while(s>24&&e.scrollWidth>e.clientWidth)e.style.fontSize=--s+"px"}
const themes=[
 ["linear-gradient(160deg,#7c3aed,#db2777)","#fff","#fde047","pop",""],
 ["repeating-linear-gradient(45deg,#fde047 0 60px,#facc15 60px 120px)","#111","#dc2626","stamp","background:#fff;border:8px solid #111;transform:rotate(-3deg)"],
 ["radial-gradient(#fff3 8px,#0000 9px) 0 0/70px 70px,#0f766e","#fff","#a7f3d0","drop","background:#064e3b;border-radius:90px"],
 ["linear-gradient(#22d3ee33 3px,#0000 3px) 0 0/80px 80px,linear-gradient(90deg,#22d3ee33 3px,#0000 3px) 0 0/80px 80px,#020617","#4ade80","#22d3ee","flip","border:6px dashed #4ade80"],
 ["repeating-conic-gradient(#fb923c 0 10deg,#f97316 10deg 20deg)","#fff","#fff","spin","background:#7c2d12;border-radius:50px"],
 ["repeating-radial-gradient(circle,#1d4ed8 0 70px,#2563eb 70px 140px)","#fff","#fef08a","left","background:#172554;transform:rotate(3deg)"],
 ["conic-gradient(#fbcfe8 25%,#f9a8d4 0 50%,#fbcfe8 0 75%,#f9a8d4 0) 0 0/160px 160px","#500724","#be185d","pop","background:#fff;border-radius:120px;box-shadow:20px 20px 0 #500724"]];
let step=0;
function theme(c){
 const [bg,ink,accent,anim,box]=themes[step++%themes.length];
 document.body.style.background=bg;document.body.style.color=ink;
 for(const id of ["title","value","note"]){$(id).style.animationName=anim}
 $("value").style.cssText+=";"+(box||"background:none;border:0;box-shadow:none;transform:none;border-radius:0");
 $("title").style.textShadow=`5px 5px 0 ${ink=="#fff"?"#0006":"#fff"}`;
 document.querySelectorAll("svg").forEach(e=>e.style.stroke=accent);
 $("bar").innerHTML=Array.from({length:c.total},(_,i)=>`<b class="${i<step?"on":""}"></b>`).join("");
 $("kick").textContent=c.kick;fit($("kick"));
 document.querySelectorAll(".m").forEach(e=>e.remove());
 [[70,1500],[820,step%2?640:1520]].forEach(([x,y])=>document.body.insertAdjacentHTML("beforeend",
  `<div class="m" style="left:${x}px;top:${y}px">${c.mascot}</div>`))}
async function show(card){
 document.body.className=card.person?"person":"";
 $("value").removeAttribute("style");
 number=typeof card.value=="number"?card.value:null;
 for(const k of ["title","value","note"]){$(k).textContent=number!==null&&k=="value"?number.toLocaleString("en"):card[k]||"";fit($(k))}
 $("value").style.fontSize=card.emoji?"360px":$("value").style.fontSize;
 $("pic").style.display=card.person?"block":"none";$("pic").textContent=card.initials||"";
 if(card.pic){const im=new Image();im.src=card.pic;$("pic").replaceChildren(im);await im.decode()}
 $("line").style.top=(card.person?1300:card.emoji?1330:1090)+"px";
 theme(card);for(const k of ["title","value"])if(!card.emoji||k=="title")fit($(k));
 await document.fonts.ready;
 if(!card.person)$("line").style.top=$("value").offsetTop+$("value").offsetHeight+30+"px";
 document.getAnimations().forEach(a=>{a.cancel();a.play();a.pause()})}
function seek(t){document.getAnimations().forEach(a=>a.currentTime=t*1000);
 if(number!==null){const e=1-(1-Math.min(t/1.4,1))**3;
  $("value").textContent=Math.round(number*e).toLocaleString("en")}}
</script>"""

def data_uri(path, kind):
    return f"data:{kind};base64," + base64.b64encode(path.read_bytes()).decode()

FUN = {  # title: (mascot, punchline)
    "Messages sent": ("💬", "Your thumbs deserve a holiday"), "Words typed": ("⌨️", "That's practically a novel"),
    "Busiest month": ("📅", "Something was clearly going on"), "Busiest day": ("🔥", "Remember this one?"),
    "Busiest hour": ("⏰", "Productivity took a hit"), "Most active weekday": ("📈", "The chosen day"),
    "Favourite word": ("🗣️", "Say it one more time"), "Top emoji": ("🏆", "The official group face"),
    "Most Chatative Member": ("📢", "Drumroll, please..."), "The Speedrunner": ("⚡", "Blink and they've replied"),
    "The Emoji Addict": ("🤪", "Words are optional"), "The Media Dealer": ("📸", "Your storage says thanks"),
    "The One-Word Wonder": ("🤏", "k."), "The NPC": ("🤖", "Dialogue options: limited"),
    "If your group was a game, it would be": ("🎮", "Final boss: the group chat")}

def card_data(card, i):
    title, value, extra = card
    d = {"title": title, "value": value, 
         "kick": FUN.get(title, ("🎉", ""))[1], "mascot": FUN.get(title, ("🎉", ""))[0]}
    if isinstance(value, tuple):
        d.update(value=value[1], emoji=True)
    if extra:
        name = value
        safe = re.sub(r'[\\/:*?"<>|]', "", name)
        d.update(person=True, note=extra[1], initials="".join(
            w[0] for w in EMOJI.sub("", name).replace("~", "").split()[:2]).upper().strip(".") or "#")
        for ext, kind in (("jpg", "jpeg"), ("jpeg", "jpeg"), ("png", "png")):
            path = HERE / "pics" / f"{safe}.{ext}"
            if path.exists():
                d["pic"] = data_uri(path, "image/" + kind)
                break
    return d

def render(deck, out):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg: raise SystemExit("Install ffmpeg and add it to PATH.")
    length = len(deck) * SECONDS
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.set_content(PAGE.replace("FONT", data_uri(HERE / "font.ttf", "font/ttf")))
        proc = subprocess.Popen(
            [ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
             "-i", "-", "-stream_loop", "-1", "-i", str(HERE / "track.mp3"),
             "-map", "0:v", "-map", "1:a", "-t", str(length),
             "-af", f"afade=t=out:st={length - 2}:d=2", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-c:a", "aac", out], stdin=subprocess.PIPE)
        for i, card in enumerate(deck):
            page.evaluate("c => show(c)", {**card_data(card, i), "total": len(deck)})
            for n in range(int(SECONDS * FPS)):
                page.evaluate("t => seek(t)", n / FPS)
                proc.stdin.write(page.screenshot(type="jpeg", quality=92))
            print(f"Card {i + 1}/{len(deck)}")
        browser.close()
    proc.stdin.close()
    if proc.wait(): raise SystemExit("ffmpeg failed.")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("--year", type=int, default=2026)
    args = ap.parse_args()
    for needed in ("font.ttf", "track.mp3"):
        if not (HERE / needed).exists(): raise SystemExit(f"Put {needed} next to recap.py")
    msgs = [m for m in parse(read_chat(args.zip)) if m[0].year == args.year]
    if not msgs: raise SystemExit(f"No messages found for {args.year}.")
    group, names = ask_names(sorted({m[1] for m in msgs}))
    render(cards(msgs, group, names, args.year), "recap.mp4")
    print("Saved recap.mp4")
