import json, os, glob, collections
import numpy as np
base = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cases')
for case in sorted(os.listdir(base)):
    d = os.path.join(base, case)
    if not os.path.isdir(d):
        continue
    print('==', case)
    for f in sorted(glob.glob(os.path.join(d, '*.geojson'))):
        fc = json.load(open(f, encoding='utf-8'))
        types = collections.Counter(ft['geometry']['type'] if ft['geometry'] else None for ft in fc['features'])
        keys = collections.Counter()
        vals = collections.defaultdict(collections.Counter)
        for ft in fc['features']:
            for k, v in ft['properties'].items():
                keys[k] += 1
                vals[k][repr(v) if not isinstance(v, float) else 'float'] += 1
        print(' ', os.path.basename(f), len(fc['features']), dict(types))
        for k in keys:
            items = vals[k].most_common(8)
            print('    ', k, len(vals[k]), items)
    for f in sorted(glob.glob(os.path.join(d, '*.asc'))):
        with open(f) as fh:
            hdr = [next(fh) for _ in range(6)]
        a = np.loadtxt(f, skiprows=6)
        nd = float(hdr[5].split()[1])
        print(' ', os.path.basename(f), a.shape, 'nodata', int((a == nd).sum()), 'min', a[a != nd].min(), 'max', a[a != nd].max())
