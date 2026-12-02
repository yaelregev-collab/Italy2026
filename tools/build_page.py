#!/usr/bin/env python3
"""Turn a Google My Maps KMZ export into the app's screen (app/src/main/assets/index.html).

Usage: python3 tools/build_page.py MAP.kmz [addresses.json] > app/src/main/assets/index.html

addresses.json (optional) maps a place name to the address line shown and sent to Waze.
Without it: the KML <address>, else an "Address:" line in the description, else the place name.
Optional environment: TRIP_TITLE (page heading), TRIP_ACCENT / TRIP_ACCENT_DARK (layer bar colour),
TRIP_SKIP_LAYERS (layer names to leave out, separated by |).
"""
import base64, html, json, os, re, sys, urllib.parse, zipfile
import xml.etree.ElementTree as ET

NS = {'k': 'http://www.opengis.net/kml/2.2'}
K = '{%s}' % NS['k']


def text(el, tag):
    return (el.findtext('k:' + tag, namespaces=NS) or '').strip()


def to_text(raw):
    """KML descriptions are loose HTML: keep line breaks, drop other tags."""
    s = re.sub(r'<br\s*/?>', '\n', raw or '', flags=re.I)
    s = re.sub(r'</?(p|div|li)[^>]*>', '\n', s, flags=re.I)
    s = re.sub(r'<img[^>]*>', '', s, flags=re.I)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s)
    s = re.sub(r'[ \t]+\n', '\n', s)
    return re.sub(r'\n{3,}', '\n\n', s).strip()


def clean_description(raw):
    return to_html(to_text(raw))


# Section headings used in map descriptions, e.g. "Opening Hours (All Week):", "Itinerary Notes:"
LABELS = re.compile(r'(?:(?<=\s)|^)(Opening Hours(?: \([^)]*\))?|Itinerary Notes|Details|Website|Address|Notes|Phone|Tips?|Prices?|Tickets?)\s*:\s*')
DAY_BREAK = re.compile(r'(?<=[^\s,])[ \t]+(?=(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b[^:\n]{0,15}:)')


def split_sections(raw):
    """Returns (blocks, address): blocks are [label, html] pairs for the info page."""
    t = to_text(raw)
    if not t:
        return [], ''
    marks = list(LABELS.finditer(t))
    if not marks:
        return [['Description', to_html(t)]], ''
    blocks, address = [], ''
    lead = t[:marks[0].start()].strip()
    if lead:
        blocks.append(['Description', to_html(lead)])
    for m, nxt in zip(marks, marks[1:] + [None]):
        label = m.group(1)
        body = t[m.end(): nxt.start() if nxt else len(t)].strip()
        if not body:
            continue
        if label == 'Address':
            address = ' '.join(body.split())
            continue
        if label.startswith('Opening Hours'):
            body = DAY_BREAK.sub('\n', body)
        blocks.append([label, to_html(body)])
    return blocks, address


def to_html(s):
    """Escape text, make links tappable, keep line breaks."""
    out = []
    for part in re.split(r'(https?://[^\s<>"]+)', s):
        if part.startswith(('http://', 'https://')):
            url = part.rstrip('.,);')
            tail = part[len(url):]
            out.append(f'<a href="{html.escape(url)}">{html.escape(url)}</a>{html.escape(tail)}')
        else:
            out.append(html.escape(part))
    return ''.join(out).replace('\n', '<br>')


def main():
    kmz = zipfile.ZipFile(sys.argv[1])
    addresses = json.load(open(sys.argv[2], encoding='utf-8')) if len(sys.argv) > 2 else {}
    kml_name = next(n for n in kmz.namelist() if n.endswith('.kml'))
    root = ET.fromstring(kmz.read(kml_name))

    styles = {st.get('id'): st.findtext('.//k:href', namespaces=NS) for st in root.iter(K + 'Style')}
    smaps = {}
    for sm in root.iter(K + 'StyleMap'):
        for pair in sm.findall('k:Pair', NS):
            if text(pair, 'key') == 'normal':
                smaps[sm.get('id')] = text(pair, 'styleUrl').lstrip('#')
    icon_cache = {}

    def icon_for(pm):
        sid = text(pm, 'styleUrl').lstrip('#')
        href = styles.get(smaps.get(sid, sid))
        if not href:
            return ''
        if href not in icon_cache:
            try:
                data = kmz.read(href)
                mime = 'image/png' if data[:4] == b'\x89PNG' else 'image/jpeg'
                icon_cache[href] = f'data:{mime};base64,' + base64.b64encode(data).decode()
            except KeyError:
                icon_cache[href] = ''
        return icon_cache[href]

    doc = root.find('k:Document', NS)
    title = text(doc, 'name') if doc is not None else 'My trip'
    folders = list(root.iter(K + 'Folder')) or [doc]

    skip = {n.strip() for n in os.environ.get('TRIP_SKIP_LAYERS', '').split('|') if n.strip()}
    places, sections = [], []
    for fi, folder in enumerate(folders):
        if text(folder, 'name') in skip:
            continue
        rows = []
        for pm in folder.findall('k:Placemark', NS):
            point = pm.find('.//k:Point/k:coordinates', NS)
            coords = pm.find('.//k:coordinates', NS) if point is None else point
            if coords is None:
                continue
            lon, lat = coords.text.strip().split()[0].split(',')[:2]
            name = text(pm, 'name') or 'Unnamed place'
            blocks, desc_addr = split_sections(text(pm, 'description'))
            addr = addresses.get(name) or text(pm, 'address') or desc_addr or name
            for d in pm.findall('.//k:Data', NS):
                label = d.get('name') or ''
                val = (d.findtext('k:value', namespaces=NS) or '').strip()
                if val and label.lower() not in ('name', 'description', 'gx_media_links'):
                    blocks.append([label, clean_description(val)])
            i = len(places)
            places.append({
                'name': name, 'addr': addr, 'icon': icon_for(pm),
                'blocks': blocks,
                'waze': f"waze://?q={urllib.parse.quote(addr)}&ll={lat},{lon}",
            })
            p = places[i]
            rows.append(
                f'<li class="place">'
                f'<img class="ic" src="{p["icon"]}" alt="">'
                f'<div class="body"><div class="name">{html.escape(name)}</div>'
                f'<div class="addr">{html.escape(addr)}</div></div>'
                f'<div class="act">'
                f'<a class="btn waze" href="{html.escape(p["waze"])}">Waze</a>'
                f'<a class="btn copy" href="copy:{html.escape(urllib.parse.quote(addr))}">Copy</a>'
                f'<button type="button" class="btn info" data-i="{i}" aria-label="Info about {html.escape(name)}">i</button>'
                f'</div></li>')
        if rows:
            sections.append(
                f'<details><summary><span class="ln">{html.escape(text(folder, "name") or title)}</span>'
                f'<span class="count">{len(rows)}</span><span class="chev" aria-hidden="true"></span></summary>'
                f'<ol>{"".join(rows)}</ol></details>')

    # icons are embedded once in the list; the info screen reuses them from there
    data = [{k: v for k, v in p.items() if k != 'icon'} for p in places]
    page = TEMPLATE.replace('__TITLE__', html.escape(os.environ.get('TRIP_TITLE') or title))
    for token, env in (('#0b7a43', 'TRIP_ACCENT'), ('#2fa565', 'TRIP_ACCENT_DARK')):
        if os.environ.get(env):
            page = page.replace(token, os.environ[env])
    page = page.replace('<!--SECTIONS-->', '\n'.join(sections))
    page = page.replace('__DATA__', json.dumps(data, ensure_ascii=False).replace('</', '<\\/'))
    sys.stdout.write(page)


TEMPLATE = r'''<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
/* Layout: collapsed layer bars; each place row = map icon | name + address | Waze, Copy, Info.
   Info opens a full-screen page with a Back button. */
:root{
  --bg:#f3f5f2; --surface:#ffffff; --fg:#17201b; --muted:#5d6a62; --line:#dde3dd;
  --accent:#0b7a43; --accent-fg:#ffffff; --waze:#1f8fd6; --chip:#eef2ee;
}
@media (prefers-color-scheme: dark){:root{
  --bg:#111613; --surface:#19201c; --fg:#e8eee9; --muted:#9aa89f; --line:#2a332e;
  --accent:#2fa565; --accent-fg:#06140c; --waze:#4cb0ee; --chip:#222b26; color-scheme:dark}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.4 system-ui,-apple-system,Roboto,sans-serif}
.wrap{max-width:720px;margin:0 auto;padding:20px 14px 40px;display:grid;gap:10px}
header{margin-bottom:8px}
h1{font-size:clamp(26px,7vw,36px);font-weight:800;margin:0;letter-spacing:-.01em}
header p{margin:6px 0 0;color:var(--muted)}
details{display:grid}
summary{list-style:none;cursor:pointer;font-weight:700;font-size:18px;background:var(--accent);color:var(--accent-fg);
  padding:14px;border-radius:6px;display:flex;align-items:center;gap:10px}
summary::-webkit-details-marker{display:none}
.ln{flex:1;min-width:0}
.count{font-size:13px;opacity:.85;font-variant-numeric:tabular-nums}
.chev{width:10px;height:10px;border-right:2.5px solid currentColor;border-bottom:2.5px solid currentColor;
  transform:rotate(45deg);margin:-5px 4px 0}
details[open] .chev{transform:rotate(-135deg);margin-top:5px}
details[open] summary{border-radius:6px 6px 0 0}
ol{list-style:none;margin:0;padding:0;background:var(--surface);border:1px solid var(--line);border-top:0;border-radius:0 0 8px 8px}
.place{display:grid;grid-template-columns:32px 1fr auto;gap:12px;align-items:center;padding:10px 12px;border-top:1px solid var(--line)}
.place:first-child{border-top:0}
.ic{width:32px;height:32px;object-fit:contain}
.body{min-width:0}
.name{font-weight:700;overflow-wrap:anywhere}
.addr{color:var(--muted);font-size:14px;overflow-wrap:anywhere}
.act{display:flex;gap:6px}
.btn{font:700 13px system-ui,Roboto,sans-serif;border-radius:6px;padding:8px 10px;cursor:pointer;text-decoration:none;
  border:1px solid var(--line);background:transparent;color:var(--fg);line-height:1.2}
.btn.waze{background:var(--waze);border-color:var(--waze);color:#fff}
.btn.info{width:34px;padding:8px 0;font-family:Georgia,serif;font-style:italic;font-size:15px;border-radius:50%}
.btn:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:420px){.place{grid-template-columns:32px 1fr}.place .act{grid-column:2}}

#info{position:fixed;inset:0;background:var(--bg);overflow-y:auto;z-index:5}
.bar{position:sticky;top:0;background:var(--accent);color:var(--accent-fg);display:flex;align-items:center;gap:8px;padding:10px 8px}
.back{font:700 16px system-ui,Roboto,sans-serif;background:transparent;border:0;color:inherit;padding:8px 10px;cursor:pointer;display:flex;align-items:center;gap:8px}
.back::before{content:"";width:10px;height:10px;border-left:2.5px solid currentColor;border-bottom:2.5px solid currentColor;transform:rotate(45deg)}
.sheet{max-width:720px;margin:0 auto;padding:20px 16px 48px;display:grid;gap:16px}
.head{display:grid;grid-template-columns:48px 1fr;gap:12px;align-items:center}
.head img{width:48px;height:48px;object-fit:contain}
.head h2{margin:0;font-size:22px;line-height:1.2;overflow-wrap:anywhere}
.head .addr{font-size:15px;margin-top:4px}
.sheet .act .btn{padding:10px 16px;font-size:15px}
.block{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:14px 16px;overflow-wrap:anywhere}
.block h3{margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
.block a{color:var(--waze)}
.empty{color:var(--muted);font-style:italic}
</style></head><body>
<div class="wrap">
<header><h1>__TITLE__</h1>
<p>Tap a layer to see its places. <b>Waze</b> navigates, <b>Copy</b> copies the address, <b>i</b> shows the details.</p></header>
<!--SECTIONS-->
</div>

<div id="info" hidden>
  <div class="bar"><button type="button" class="back" id="back">Back to list</button></div>
  <div class="sheet">
    <div class="head"><img id="i-icon" alt=""><div><h2 id="i-name"></h2><div class="addr" id="i-addr"></div></div></div>
    <div class="act"><a class="btn waze" id="i-waze">Waze</a><a class="btn copy" id="i-copy">Copy</a></div>
    <div id="i-blocks"></div>
  </div>
</div>

<script>
const PLACES = __DATA__;
const $ = id => document.getElementById(id);
let scrollY = 0;
function esc(s){const d=document.createElement('div');d.textContent=s;return d.innerHTML}
function openInfo(i){
  const p = PLACES[i];
  scrollY = window.scrollY;
  $('i-icon').src = document.querySelector('.info[data-i="'+i+'"]').closest('.place').querySelector('.ic').src;
  $('i-name').textContent = p.name;
  $('i-addr').textContent = p.addr;
  $('i-waze').href = p.waze;
  $('i-copy').href = 'copy:' + encodeURIComponent(p.addr);
  let h = '';
  for (const [label, val] of p.blocks) h += '<div class="block"><h3>' + esc(label) + '</h3>' + val + '</div>';
  if (!h) h = '<div class="block"><span class="empty">No description on the map for this place.</span></div>';
  $('i-blocks').innerHTML = h;
  $('info').hidden = false;
  $('info').scrollTop = 0;
  document.querySelector('.wrap').setAttribute('aria-hidden','true');
}
// returns true when it closed the info page (the app's Back key uses this)
function closeInfo(){
  if ($('info').hidden) return false;
  $('info').hidden = true;
  document.querySelector('.wrap').removeAttribute('aria-hidden');
  window.scrollTo(0, scrollY);
  return true;
}
$('back').addEventListener('click', closeInfo);
document.addEventListener('click', e => {
  const b = e.target.closest('.info'); if (b) { openInfo(+b.dataset.i); return; }
  const c = e.target.closest('a.copy'); if (c) { const t=c.textContent; c.textContent='Copied'; setTimeout(()=>c.textContent=t,1500); }
});
</script></body></html>
'''

if __name__ == '__main__':
    main()
