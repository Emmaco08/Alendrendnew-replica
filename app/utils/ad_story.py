"""Compose a readable 3:1 campaign from recognised copy and the source artwork."""
import colorsys
import json
import re
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from app.utils.ad_artwork import FONTS

SIZE = (1080, 360)
PANEL = 402
FOOT = 294


def _palette(image):
    swatch = image.resize((120,120)).quantize(colors=16).convert('RGB')
    colours = sorted(swatch.getcolors(), reverse=True)
    def light(c):
        return (299*c[0]+587*c[1]+114*c[2])/1000
    def hue(c):
        return colorsys.rgb_to_hsv(*c)[0]
    dark = next((c for _, c in colours if light(c)<95 and max(c)-min(c)>25), None)
    dark = dark or next((c for _,c in colours if light(c)<95), (16,22,34))
    bright = [(n,c) for n,c in colours if light(c) > light(dark)+90 and max(c)-min(c)>38]
    bright.sort(key=lambda pair: pair[0]**.4*(max(pair[1])-min(pair[1])), reverse=True)
    accent = bright[0][1] if bright else (242,242,242)
    detail = next((c for n,c in bright if min(abs(hue(c)-hue(accent)),1-abs(hue(c)-hue(accent)))>.08),accent)
    return ['#%02x%02x%02x' % c for c in (dark,accent,detail)]


def _hero(art):
    """Find a dominant panel bounded by whitespace, retaining display lettering."""
    small = art.copy()
    small.thumbnail((300,380))
    w,h = small.size
    mask = Image.new('L',small.size)
    mask.putdata([255 if min(c)<180 else 0 for c in small.getdata()])
    levels = list(mask.resize((1,h),Image.Resampling.BOX).getdata())
    busy = [i for i,v in enumerate(levels) if v>45]
    if not busy:
        return [0,0,1,1]
    spans = []
    start = prev = busy[0]
    for y in busy[1:]:
        if y-prev > max(3,.018*h):
            spans.append((start,prev+1))
            start = y
        prev = y
    spans.append((start,prev+1))
    top,end = max(spans,key=lambda span:sum(levels[slice(*span)]))
    if end-top < .13*h or end-top > .84*h:
        return [0,0,1,1]
    while end<h and levels[end]>4:
        end += 1
    while top and levels[top-1]>4:
        top -= 1
    band = mask.crop((0,top,w,end)).resize((w,1),Image.Resampling.BOX)
    columns = [i for i,val in enumerate(band.getdata()) if val>12]
    if not columns:
        return [0,0,1,1]
    return [max(0,columns[0]/w-.02),max(0,top/h-.003),
            min(1,columns[-1]/w+.025),min(1,end/h+.012)]


def _wordmark(art, upper):
    """Retain a small printed logo above the main design even when OCR misses it."""
    if not .035 < upper < .5:
        return None
    strip = art.crop((0,0,art.width,int(upper*art.height)))
    background = Image.new('RGB', strip.size, strip.getpixel((0,0)))
    channels = ImageChops.difference(strip, background).split()
    diff = ImageChops.lighter(ImageChops.lighter(*channels[:2]),channels[2])
    box = diff.point(lambda n: 255 if n>120 else 0).getbbox()
    if not box:
        return None
    mark = strip.crop(box)
    if mark.width < art.width*.1 or mark.height < 4 or mark.width < 2*mark.height:
        return None
    mark.putalpha(diff.crop(box).point(lambda n: min(255,max(0,(n-64)*2))))
    return ImageOps.contain(mark,(390,35),Image.Resampling.LANCZOS)


def analyse(art, raw):
    """OCR boxes are normalised in the browser. Never infer missing contact values."""
    lines = json.loads(raw)
    if not isinstance(lines,list) or len(lines)>300:
        raise ValueError('Choose a flyer with fewer lines.')
    hero = _hero(art)
    brand = action = site = ''
    phones, address, extras, offers, points, headline, unsure = [],[],[],[],[],[],[]
    heading = ''
    for line in lines:
        if not isinstance(line,dict) or not isinstance(line.get('text'),str):
            raise ValueError('Invalid recognised text.')
        text = line['text'].strip(' \t\n|•_*·')
        if not 2<=len(text)<=180:
            continue
        x,y,r,b = line['box']
        if not (0 <= x < r <= 1 and 0 <= y < b <= 1):
            raise ValueError('Invalid text location.')
        if '{' in text and ')' in text and '}' not in text:
            text = text.replace('{','(')
        text = re.sub(r'^Ist (?=[Ff]loor)', '1st ', text)
        middle = (y+b)/2
        confidence = line['confidence']
        web = re.search(r'(?:https?://|www\.)[\w./-]+|[\w.+-]+@[\w.-]+\.\w+|[\w.-]+\.(?:com|ng|net|org|co|io)\b[\w./-]*',text,re.I)
        numbers = re.findall(r'(?<!\w)\+?\d[\d() .-]{6,}\d(?!\w)',text)
        if web:
            if not site:
                site = web[0]
            elif web[0] != site:
                extras.append(web[0])
        elif numbers and any(len(re.sub(r'\D','',num))>=8 for num in numbers):
            phones.extend(numbers)
        elif re.fullmatch(r'(?:contact[s]?|visit|call|tel|phone|location|address)[: ]*',text,re.I):
            continue
        elif confidence<38 or (len(text)<=4 and confidence<75):
            unsure.append(text)
        elif re.fullmatch(r'(apply|join|call|order|register|shop|book|sign up|enrol[l]?|buy|visit|contact|learn|get|subscribe|discover|reserve)\b.{0,19}',text,re.I):
            action = text
        elif middle < hero[1] and not brand:
            brand = text
        elif hero != [0,0,1,1] and hero[1] <= middle <= hero[3] and x < hero[2] and r > hero[0]:
            # The actual artwork is more reliable than OCR of display type.
            headline.append(text)
        elif re.match(r'^(key highlights|benefits|highlights|features|what you get|our services|courses|programmes|services)\b',text,re.I):
            heading = text.rstrip(': ').capitalize()
        elif re.search(r'\b(?:location|address|floor|street|avenue|road|expressway|building|suite|highway|junction)\b', text,re.I) or (address and middle>.87 and len(text)>10):
            address.append(re.sub(r'^(?:location|address)\b[ :]*','',text,flags=re.I))
        elif re.search(r'\b(?:limited|deadline|ends|early bird|while stocks|offer valid)\b',text,re.I):
            extras.insert(0,text)
        elif text.startswith('@') or (text.isupper() and len(text)>5 and middle>.72):
            extras.append(text)
        elif len(text)>33 or len(text.split())>=6:
            points.append(text)
        else:
            offers.append(text)
    training = re.search(r'\b(training|skills|classes|courses?|internship|programmes?)\b',' '.join(headline+points+offers),re.I)
    pages = []
    def add(title, items):
        if items:
            pages.append(dict(title=title, items=items))
    add('Programmes available' if training else 'Overview',offers)
    add(heading or 'Highlights',points)
    if address or extras:
        # OCR can split a company name into partial lines near the social icons.
        # Keep questionable fragments in the transcript for review.
        if not brand and any(t.startswith('&') for t in extras):
            unsure.extend(t for t in extras if t.isupper())
            extras = [t for t in extras if not t.isupper()]
        title = extras.pop(0) if extras and re.search('limited|deadline|offer',extras[0],re.I) else 'Contact details'
        add(title, ([' '.join(address)] if address else [])+extras or [title])
    if not pages:
        add('More information',[site or action or brand or ' '.join(phones)])
    return dict(brand=brand,action=action,site=site,phones=list(dict.fromkeys(phones)),
                pages=pages,hero=hero,palette=_palette(art),uncertain=unsure,original=[line['text'] for line in lines])


@lru_cache(maxsize=90)
def _font(size,weight=700):
    return ImageFont.truetype(str(FONTS / f'Inter-{weight}-normal.ttf'), size)


def _fit(text, width, size, minimum=15, weight=700):
    for pt in range(size,minimum-1,-1):
        font = _font(pt,weight)
        if font.getlength(text)<=width:
            return font
    raise ValueError('Shorten the line “'+text[:36]+'…” or move part to a new line.')


def _wrap(text, font, width):
    lines = ['']
    for word in text.split():
        candidate = (lines[-1]+' '+word).strip()
        if font.getlength(candidate)<=width:
            lines[-1] = candidate
        else:
            if font.getlength(word)>width:
                raise ValueError('Shorten this word or add a space in “'+word[:30]+'…”.')
            lines.append(word)
    return lines


def _pages(pages):
    """Pack variable-length lists without ellipsising any terms."""
    for page in pages:
        if not isinstance(page,dict) or not isinstance(page.get('items'),list):
            raise ValueError('Review each scene before creating the banner.')
        title = page['title'].strip()
        items = [s.strip() for s in page['items'] if s.strip()]
        if not title or not items or len(items)>40 or any(len(s)>300 for s in [title]+items):
            raise ValueError('Each scene needs a short heading and at least one detail.')
        if len(items) >= 5 and max(_font(19,600).getlength(s) for s in items)<=278:
            for i in range(0,len(items),6):
                yield title,items[i:i+6],2
        else:
            group, count = [],0
            for item in items:
                length = len(_wrap(item,_font(21,600),576))
                if length>6:
                    raise ValueError('Break long paragraphs into shorter points.')
                if group and (count+length>6 or len(group)==4):
                    yield title,group,1
                    group,count = [],0
                group.append(item)
                count += length
            if group:
                yield title,group,1


def render_story(art, raw):
    if not raw or len(raw)>18000:
        raise ValueError('Review the recognised details before generating the banner.')
    script = json.loads(raw)
    if not isinstance(script,dict):
        raise ValueError('Invalid ad details.')
    palette = script['palette']
    if not isinstance(palette,list) or len(palette)!=3 or not all(re.fullmatch('#[a-fA-F0-9]{6}',c) for c in palette):
        raise ValueError('Select three colours.')
    navy,gold,blue = palette
    brand,cta,site = [script[k].strip() for k in ('brand','action','site')]
    phones = script['phones']
    if not isinstance(phones,list) or not all(isinstance(p,str) for p in phones):
        raise ValueError('Check the contact numbers.')
    phone = '    /    '.join(phones)
    if not isinstance(script['pages'],list) or len(script['pages'])>8:
        raise ValueError('Choose up to eight scenes.')
    if max(map(len,(brand,cta,site,phone)))>120:
        raise ValueError('Shorten the brand name, button or contact line.')
    x,y,r,b = script['hero']
    if not (0<=x<r<=1 and 0<=y<b<=1):
        raise ValueError('Adjust the artwork bounds.')
    crop = art.crop((int(x*art.width),int(y*art.height),round(r*art.width),round(b*art.height)))
    if min(crop.size)<5:
        raise ValueError('Choose a larger artwork area.')
    pages = list(_pages(script['pages']))
    if not 1<=len(pages)<=8:
        raise ValueError('Use one to eight scenes. Group shorter items or remove duplicates.')
    base = Image.new('RGB',SIZE,navy)
    d = ImageDraw.Draw(base)
    d.rectangle((0,0,PANEL-1,FOOT-1),fill=crop.getpixel((0,0)))
    hero = ImageOps.contain(crop,(PANEL,FOOT),Image.Resampling.LANCZOS)
    hx,hy = (PANEL-hero.width)//2,(FOOT-hero.height)//2
    base.paste(hero,(hx,hy))
    left = PANEL+34
    for i in range(3):
        a = left+i*9
        d.polygon([(a,47),(a+6,47),(a+12,29),(a+6,29)],fill=blue if i==2 else gold)
    logo = _wordmark(art,y) if not brand else None
    if logo:
        base.paste(logo,(left+46,38-logo.height//2),logo)
    else:
        d.text((left+46,38),brand.upper(),font=_fit(brand.upper(),436,18),fill=gold,anchor='lm')
    d.rectangle((0,FOOT,1079,359), fill=gold)
    # One persistent action strip keeps contact details readable across scenes.
    if cta:
        d.rounded_rectangle((18,FOOT+10,192,349),radius=23,fill=navy)
        d.text((89,326),cta,font=_fit(cta,112,21),anchor='mm',fill='white')
        d.line([(154,333),(168,319),(156,319)],fill='white',width=3)
        d.line([(168,319),(168,331)],fill='white',width=3)
    start = 214 if cta else 30
    if site:
        d.text((start,326),site,font=_fit(site,382 if phone else 1040-start,23),anchor='lm',fill=navy)
    if phone:
        d.text((1054,326),phone,font=_fit(phone,433 if site else 1040-start,22,14),anchor='rm',fill=navy)

    cards,holds = [],[]
    for index,(title,items,cols) in enumerate(pages):
        card = base.copy()
        pen = ImageDraw.Draw(card)
        for i in range(len(pages)):
            tw = 98/len(pages)
            px = 948+i*tw
            pen.rounded_rectangle((px,35,px+tw-4,40),radius=2,fill=gold if i==index else blue)
        pen.text((left,95),title,font=_fit(title,601,41,20,800),anchor='lm',fill='white')
        rows = (len(items)+cols-1)//cols
        if cols==2:
            font = _fit(max(items,key=lambda s:_font(21,600).getlength(s)),278,22,18,600)
            groups = [[s] for s in items]
        else:
            for pt in range(27,20,-1):
                font = _font(pt,600)
                groups = [_wrap(s,font,576) for s in items]
                fits = sum(map(len,groups)) <= min(6,144//(pt+3))
                orphan = any(len(group)>1 and len(group[-1].split())==1 for group in groups)
                if fits and not orphan:
                    break
        line_height = font.size+3
        count = sum(map(len,groups)) if cols==1 else rows
        gap = min(16,(145-count*line_height)//max(1,rows-1))
        top = 136
        for i,group in enumerate(groups):
            px = left+(i//rows)*314
            if i==rows:
                top = 136
            cy = top+line_height//2
            pen.ellipse((px,cy-5,px+10,cy+5),fill=gold)
            for line in group:
                pen.text((px+23,top+line_height//2),line,font=font,fill='white',anchor='lm')
                top += line_height
            top += gap
        cards.append(card)
        holds.append(max(4200,min(8300,180*len(' '.join(items).split())+1300)))

    # Start on a complete frame for paused clients. Stagger the heading, copy
    # and progress marks while keeping the original graphic and contacts legible.
    pal = cards[0].quantize(colors=248)
    encoded, durations = [], []
    def append(frame, delay):
        encoded.append(frame.quantize(palette=pal, dither=Image.Dither.NONE))
        durations.append(delay)

    for index, card in enumerate(cards):
        append(card,holds[index])
        next_card = cards[(index+1)%len(cards)]
        for step in range(1,13):
            f = card.copy()
            if step>=6:
                f.paste(next_card.crop((940,22,1060,55)),(940,22))
            for delay,top,bottom in ((0,62,130),(2,130,FOOT)):
                t = max(0,min(1,(step-delay)/10))
                source = card if t<.5 else next_card
                amount = (2*t if t<.5 else 2-2*t)**2
                block = source.crop((PANEL,top,1080,bottom))
                plain = Image.new('RGB',block.size,navy)
                f.paste(plain,(PANEL,top))
                offset = round(amount*30)
                moved = Image.blend(block,plain,amount)
                if t<.5:
                    moved = moved.crop((0,offset,block.width,block.height))
                    f.paste(moved,(PANEL,top))
                else:
                    moved = moved.crop((0,0,block.width,block.height-offset))
                    f.paste(moved,(PANEL,top+offset))
            # Sweep an accent along the action strip between scenes.
            cursor = int(1080*step/12)
            ImageDraw.Draw(f).rectangle((max(0,cursor-175),FOOT,cursor,FOOT+3),fill=blue)
            append(f,60)
    out=BytesIO()
    encoded[0].save(out,'GIF',save_all=True,append_images=encoded[1:],loop=0,duration=durations,optimize=False)
    return out.getvalue()
