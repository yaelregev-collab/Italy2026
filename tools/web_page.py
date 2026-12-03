#!/usr/bin/env python3
"""Turn a trip's app screen (from build_page.py) into a web page for iPhone (published as a claude.ai artifact).

Usage: python3 tools/web_page.py app/src/<trip>/assets/index.html > web/<trip>.html

Differences from the Android screen:
- Waze buttons are Waze's own https links (on iPhone they open the Waze app and start navigating to the pin).
- Copy buttons use the browser clipboard.
- No page skeleton (the artifact host adds it), theme follows the viewer's light/dark choice, safe-area aware.
"""
import html, re, sys, urllib.parse

src = open(sys.argv[1], encoding='utf-8').read()


def sub1(pattern, repl, s, flags=0, literal=True):
    """Replace exactly one match; repl is taken literally unless literal=False (to use groups)."""
    out, n = re.subn(pattern, (lambda _m: repl) if literal else repl, s, count=1, flags=flags)
    if n != 1:
        sys.exit(f'web_page.py: expected text not found: {pattern[:60]}')
    return out


# page skeleton -> content only
s = sub1(r'<!doctype html><html><head><meta charset="utf-8">\s*<meta name="viewport"[^>]*>\s*', '', src)
s = sub1(r'(<title>[^<]*</title>)', r'\1\n<meta name="claude:viewport-fit-sides" content="cover">', s, literal=False)
s = sub1(r'</style></head><body>', '</style>', s)
s = sub1(r'</script></body></html>\s*$', '</script>\n', s)

# theme: dark values apply for the system setting and for an explicit dark choice, never over an explicit light one
m = re.search(r'@media \(prefers-color-scheme: dark\)\{:root\{(.*?)\}\}', s, re.S)
dark = m.group(1)
s = s.replace(m.group(0),
              '@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){' + dark + '}}\n'
              ':root[data-theme="dark"]{' + dark + '}\n:root[data-theme="light"]{color-scheme:light}')

# side gutters and safe areas
s = sub1(r'\.wrap\{max-width:720px;margin:0 auto;padding:20px 14px 40px;',
         '.wrap{max-width:720px;margin:0 auto;padding-block:20px 40px;'
         'padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));', s)
s = sub1(r'padding:10px 8px\}',
         'padding:calc(10px + env(safe-area-inset-top,0px)) max(8px,env(safe-area-inset-right,0px)) 10px max(8px,env(safe-area-inset-left,0px))}', s)
s = sub1(r'\.sheet\{max-width:720px;margin:0 auto;padding:20px 16px 48px;',
         '.sheet{max-width:720px;margin:0 auto;padding-block:20px calc(48px + env(safe-area-inset-bottom,0px));'
         'padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));', s)


# list rows: Waze -> https link, Copy -> clipboard button
def waze_web(m):
    return f'href="https://waze.com/ul?ll={m.group(1)},{m.group(2)}&amp;navigate=yes" target="_blank" rel="noopener"'


s = re.sub(r'href="waze://\?q=[^"]*?&amp;ll=(-?[\d.]+),(-?[\d.]+)"', waze_web, s)


def copy_btn(m):
    addr = urllib.parse.unquote(html.unescape(m.group(1)))
    return f'<button type="button" class="btn copy" data-t="{html.escape(addr)}">Copy</button>'


s = re.sub(r'<a class="btn copy" href="copy:([^"]*)">Copy</a>', copy_btn, s)
if 'waze://' in s.split('const PLACES')[0] or 'href="copy:' in s:
    sys.exit('web_page.py: some list buttons were not converted')

# info page buttons
s = sub1(r'<a class="btn waze" id="i-waze">Waze</a><a class="btn copy" id="i-copy">Copy</a>',
         '<a class="btn waze" id="i-waze" target="_blank" rel="noopener">Waze</a>'
         '<button type="button" class="btn copy" id="i-copy">Copy</button>', s)
s = sub1(r"\$\('i-waze'\)\.href = p\.waze;",
         "const ll = (p.waze.match(/ll=(-?[\\d.]+,-?[\\d.]+)/) || [])[1];\n"
         "  $('i-waze').href = ll ? 'https://waze.com/ul?ll=' + ll + '&navigate=yes' : 'https://waze.com/ul?q=' + encodeURIComponent(p.addr) + '&navigate=yes';", s)
s = sub1(r"\$\('i-copy'\)\.href = 'copy:' \+ encodeURIComponent\(p\.addr\);", "$('i-copy').dataset.t = p.addr;", s)

# clipboard copy with a fallback that selects the address
s = sub1(r"  const c = e\.target\.closest\('a\.copy'\);.*?\n",
         "  const c = e.target.closest('button.copy'); if (c) copyText(c);\n", s, re.S)
s = sub1(r"\$\('back'\)\.addEventListener\('click', closeInfo\);",
         """$('back').addEventListener('click', closeInfo);
function copyText(btn){
  const t = btn.dataset.t || '';
  const done = label => { btn.textContent = label; setTimeout(() => btn.textContent = 'Copy', 1500); };
  const fallback = () => {
    const box = btn.closest('.place, .sheet').querySelector('.addr');
    const r = document.createRange(); r.selectNodeContents(box);
    const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r); done('Selected');
  };
  try { navigator.clipboard.writeText(t).then(() => done('Copied'), fallback); } catch (_) { fallback(); }
}""", s)
s = s.replace('.addr{color:var(--muted);font-size:14px;overflow-wrap:anywhere}',
              '.addr{color:var(--muted);font-size:14px;overflow-wrap:anywhere;-webkit-user-select:text;user-select:text}', 1)

sys.stdout.write(s)
