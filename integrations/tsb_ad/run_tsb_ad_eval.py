import sys, os, json, itertools, time, warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from multiprocessing import Pool
os.chdir('/home/user/work/tsbad')
from TSB_AD.evaluation.metrics import get_metrics
from TSB_AD.evaluation.basic_metrics import generate_curve
def vus_only(s,l,sw):
    r=generate_curve(l.astype(int), s, sw, 'opt', 250)
    return {'VUS-PR': r[7], 'VUS-ROC': r[6]}
from TSB_AD.utils.slidingWindows import find_length_rank
from TSB_AD.model_wrapper import run_Semisupervise_AD
from TSB_AD.HP_list import Uni_algo_HP_dict

mode = sys.argv[1]  # tune or eva
out = sys.argv[2]
D = 'Datasets/TSB-AD-U/'
if mode == 'tune':
    files = pd.read_csv('Datasets/File_List/TSB-AD-U-Tuning.csv')['file_name'].values
    hp = Uni_algo_HP_dict['OptiStreamAI']
    keys, vals = zip(*hp.items())
    combos = [dict(zip(keys, v)) for v in itertools.product(*vals)]
else:
    files = pd.read_csv('Datasets/File_List/TSB-AD-U-Eva.csv')['file_name'].values
    combos = [json.loads(sys.argv[3])]

def job(fn):
    df = pd.read_csv(D + fn).dropna()
    data = df.iloc[:, 0:-1].values.astype(float)
    label = df['Label'].astype(int).to_numpy()
    sw = find_length_rank(data[:, 0].reshape(-1, 1), rank=1)
    tr = int(fn.split('.')[0].split('_')[-3])
    rows = []
    for p in combos:
        t = time.time()
        try:
            s = run_Semisupervise_AD('OptiStreamAI', data[:tr], data, **p)
            r = vus_only(s, label, sw) if mode == 'tune' else get_metrics(s, label, slidingWindow=sw)
        except Exception as e:
            r = {'error': repr(e)[:200]}
        r.update(file=fn, params=json.dumps(p), sec=round(time.time() - t, 1))
        rows.append(r)
    print(fn, 'done', flush=True)
    return rows

if __name__ == '__main__':
    with Pool(4) as pool:
        files = sorted(files, key=lambda f: -os.path.getsize(D + f))
        res = pool.map(job, files, chunksize=1)
    pd.DataFrame([r for rr in res for r in rr]).to_csv(out, index=False)
