"""Draw the benchmark charts in docs/img/ from bench/charts.json.

  python3 bench/make_charts.py            write the SVG files
  python3 bench/make_charts.py --check    exit 1 if a file in docs/img/ differs from what would be written

Standard library only. The charts are static SVG for the README: horizontal bars from one baseline, every bar
labelled with its value, light and dark colours chosen by the viewer's colour scheme. The numbers live in
charts.json, each with the text it appears as in docs/benchmarks.md, which is the table view of these charts.
"""
import argparse
from decimal import ROUND_HALF_UP, Decimal
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'bench/charts.json'
OUT = ROOT/'docs/img'

WIDTH = 560
PAD = 20                 # card padding
LABEL_W = 132            # row-label column, right-aligned
BAR_X = PAD + LABEL_W + 10
BAR_MAX = 300            # width of a bar at the panel's maximum
BAR_H = 16
GAP = 2                  # surface gap between the two bars of one row
FONT = 'system-ui,-apple-system,&quot;Segoe UI&quot;,sans-serif'

# light / dark values for every role. Series colours are the first two categorical slots of the palette;
# the pair was checked for colour-vision separation and contrast in both modes.
ROLES = {
    'surface': ('#ffffff', '#191919'),
    'border':  ('#e3e3e3', '#343434'),
    'ink':     ('#191919', '#efefef'),
    'ink2':    ('#666666', '#9c9c9c'),
    'axis':    ('#c2c2c2', '#474747'),
    's1':      ('#257de0', '#338ced'),
    's2':      ('#f47230', '#e76624'),
    'focus':   ('#257de0', '#338ced'),
    'muted':   ('#b0b0b0', '#5e5e5e'),
}


def style(force=None):
    def block(index):
        return ''.join(f'.{role}{{{"stroke" if role in ("border", "axis") else "fill"}:{values[index]}}}' for role, values in ROLES.items())
    if force:
        return block(0 if force == 'light' else 1)
    return block(0) + '@media (prefers-color-scheme:dark){' + block(1) + '}'


def number(value):
    if isinstance(value, float) and not value.is_integer():
        return str(Decimal(str(value)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))   # 47.25 -> 47.3
    return f'{int(value):,}'


def bar_value(bar):
    if 'mean_of' in bar:
        return float(sum(Decimal(str(v)) for v in bar['mean_of'])/len(bar['mean_of']))
    return bar['value']


def text(x, y, body, cls='ink', size=12, anchor='start', weight=None):
    extra = f' font-weight="{weight}"' if weight else ''
    return f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" text-anchor="{anchor}"{extra}>{html.escape(body)}</text>'


def bar_path(x, y, width, height, radius=4):
    """A bar that is square at the baseline and rounded at the data end."""
    width = max(width, 1)
    r = min(radius, width, height/2)
    return (f'M{x},{y}h{width-r:.1f}a{r},{r} 0 0 1 {r},{r}v{height-2*r:.1f}a{r},{r} 0 0 1 -{r},{r}h-{width-r:.1f}z')


def draw(chart, machine, force=None):
    parts, y = [], PAD + 14
    parts.append(text(PAD, y, chart['title'], size=15, weight=600))
    y += 18
    parts.append(text(PAD, y, chart['subtitle'], cls='ink2'))
    y += 14
    # legend: one swatch per series; one per line when the labels are long
    x = PAD
    for series in chart['series']:
        parts.append(f'<rect x="{x}" y="{y+2}" width="10" height="10" rx="2" class="{series["key"]}"/>')
        parts.append(text(x + 15, y + 11, series['label'], cls='ink2'))
        if chart.get('legend_rows'):
            y += 18
        else:
            x += 15 + round(5.6*len(series['label'])) + 20      # an estimate of the text width at 12px
    y += 12 if chart.get('legend_rows') else 30
    for panel in chart['panels']:
        parts.append(text(PAD, y + 4, panel['label'], weight=600))
        y += 16
        top = y
        for row in panel['rows']:
            group = len(row['bars'])*BAR_H + (len(row['bars'])-1)*GAP
            parts.append(text(BAR_X - 10, y + group/2 + 4, row['label'], cls='ink2', anchor='end'))
            for bar in row['bars']:
                value = bar_value(bar)
                width = BAR_MAX*value/panel['max']
                parts.append(f'<path d="{bar_path(BAR_X, y, width, BAR_H)}" class="{bar["series"]}"/>')
                parts.append(text(BAR_X + max(width, 1) + 7, y + BAR_H/2 + 4, number(value)))
                y += BAR_H + GAP
            y += 8 - GAP
        parts.append(f'<line x1="{BAR_X}" y1="{top-3}" x2="{BAR_X}" y2="{y-5}" class="axis" stroke-width="1"/>')
        y += 12
    for line in chart['notes'] + [machine + '. Numbers vary with the machine.']:
        parts.append(text(PAD, y + 4, line, cls='ink2', size=11))
        y += 15
    height = int(y + PAD - 8)
    label = html.escape(chart['title'] + '. ' + chart['subtitle'] + '.', quote=True)
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" '
            f'role="img" aria-label="{label}" font-family="{FONT}">'
            f'<title>{html.escape(chart["title"])}</title>'
            f'<style>{style(force)}</style>'
            f'<rect x="0.5" y="0.5" width="{WIDTH-1}" height="{height-1}" rx="12" class="surface"/>'
            f'<rect x="0.5" y="0.5" width="{WIDTH-1}" height="{height-1}" rx="12" fill="none" class="border" stroke-width="1"/>')
    return head + ''.join(parts) + '</svg>\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true', help='compare instead of writing')
    parser.add_argument('--out', type=Path, default=OUT)
    parser.add_argument('--force', choices=['light', 'dark'], help='one colour scheme only (for previews)')
    args = parser.parse_args()
    data = json.loads(DATA.read_text())
    stale = []
    args.out.mkdir(parents=True, exist_ok=True)
    for chart in data['charts']:
        svg, target = draw(chart, data['machine'], args.force), args.out/chart['file']
        if args.check:
            if not target.is_file() or target.read_text() != svg:
                stale.append(chart['file'])
        else:
            target.write_text(svg)
            print(target.relative_to(ROOT) if target.is_relative_to(ROOT) else target)
    if stale:
        raise SystemExit('Out of date: ' + ', '.join(stale) + '. Run: python3 bench/make_charts.py')


if __name__ == '__main__':
    main()
