import numpy as np
import pandas as pd

RI_TABLE = {1:0.00,2:0.00,3:0.58,4:0.90,5:1.12,6:1.24,7:1.32,8:1.41,9:1.45,10:1.49}

def _to_array(matrix_like):
    return np.array(matrix_like, dtype=float)

def priority_vector_eigen(matrix):
    A = _to_array(matrix)
    vals, vecs = np.linalg.eig(A)
    idx = np.argmax(vals.real)
    principal = np.abs(vecs[:, idx].real)
    pv = principal / principal.sum()
    return pv

def consistency_ratio(matrix):
    A = _to_array(matrix)
    n = A.shape[0]
    vals, vecs = np.linalg.eig(A)
    lambda_max = max(vals.real)
    CI = (lambda_max - n) / (n - 1) if n > 1 else 0.0
    RI = RI_TABLE.get(n, 1.49)
    CR = CI / RI if RI != 0 else 0.0
    return CR, CI, lambda_max

def ahp_compute(criteria_pairwise, alternatives_perf):
    W = priority_vector_eigen(criteria_pairwise)
    CR, CI, lam = consistency_ratio(criteria_pairwise)
    df = pd.DataFrame(alternatives_perf).astype(float)
    col_sums = df.sum(axis=0).replace(0, 1)
    norm = df / col_sums
    scores = norm.values.dot(W)
    result = pd.DataFrame({
        'alternative': df.index.astype(str),
        'score': scores
    }).sort_values('score', ascending=False).reset_index(drop=True)
    return {
        'criteria_weights': W,
        'consistency_ratio': CR,
        'consistency_index': CI,
        'lambda_max': lam,
        'ranking': result,
        'normalized_alternatives': norm
    }

def hitung_ahp(criteria_file, alternatives_file, out_file='uploads/hasil.xlsx'):
    # read files
    crit = pd.read_csv(criteria_file, header=0, index_col=0)
    # convert fractional strings like '1/3' to float
    crit = crit.applymap(lambda x: float(eval(x)) if isinstance(x, str) and '/' in x else x)
    crit_vals = crit.values

    alt = pd.read_csv(alternatives_file, index_col=0)
    alt_mod = alt.copy()
    for col in alt_mod.columns:
        if col.lower() in ['penghasilan','tanggungan']:
            alt_mod[col] = 1 / (alt_mod[col].replace(0, 0.0001))
        else:
            alt_mod[col] = alt_mod[col]

    res = ahp_compute(crit_vals, alt_mod)
    # save results
    with pd.ExcelWriter(out_file) as writer:
        res['ranking'].to_excel(writer, sheet_name='Ranking', index=False)
        pd.DataFrame({'criteria_weight': res['criteria_weights']}).to_excel(writer, sheet_name='Weights', index=False)
        res['normalized_alternatives'].to_excel(writer, sheet_name='Normalized')
    return res
