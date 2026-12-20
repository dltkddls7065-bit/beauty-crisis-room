"""openFDA cosmetic event ZIP -> reproducible case-level analytic file.

Usage: python prepare_data.py --zip cosmetic-event-0001-of-0001.json.zip
One record per report_number; product and reaction lists are retained as pipe-separated strings.
No person-level identifiers (patient age/gender) are exported.
"""
from __future__ import annotations
import argparse
import json
import re
import zipfile
from collections import Counter
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'data'

# Exploratory categories are not medical diagnostic categories. A case can receive
# multiple tags, so group totals should never be summed as if mutually exclusive.
PATTERNS = {
    '피부 자극·발적': r'rash|erythema|dermatitis|skin irritation|skin redness|skin inflammation',
    '가려움·과민반응': r'pruritus|hypersensitivity|urticaria|itch|allergic',
    '화상·수포': r'burn|blister|exfoliation|skin ulcer',
    '탈모·모발': r'alopecia|hair loss|trichorrhexis|hair texture|hair break',
    '부종': r'swelling|oedema|edema',
    '안구·눈가': r'eye irritation|eye pain|eye swelling|ocular|eyelid|vision blurred|conjunctiv',
    '종양 언급(인과 미확인)': r'cancer|neoplasm|mesothelioma|carcinoma|malignant|tumou?r',
}
COMPILED = {k: re.compile(v, re.I) for k,v in PATTERNS.items()}
POWDER = re.compile(r'powder|talc|shower to shower', re.I)


def clean_str(value: object) -> str:
    return str(value).replace('|','/').replace('\n',' ').strip() if value is not None else ''


def unique_in_order(items: list[str]) -> list[str]:
    return list(dict.fromkeys(x for x in items if x))


def label_reactions(terms: list[str]) -> list[str]:
    text = ' | '.join(terms)
    tags = [name for name, pattern in COMPILED.items() if pattern.search(text)]
    return tags or ['기타·미분류']


def normalize_report(rec: dict) -> dict:
    suspect = unique_in_order([clean_str(p.get('product_name','')) for p in rec.get('products', [])
                              if p.get('role','').lower() == 'suspect'])
    reactions = unique_in_order([clean_str(x) for x in rec.get('reactions', [])])
    outcomes = unique_in_order([clean_str(x) for x in rec.get('outcomes', [])])
    date = pd.to_datetime(rec.get('initial_received_date',''),format='%Y%m%d',errors='coerce')
    return {
        'report_id': clean_str(rec.get('report_number')),
        'received_date': date.strftime('%Y-%m-%d') if pd.notna(date) else '',
        'report_type': clean_str(rec.get('report_type')),
        'suspect_products': ' | '.join(suspect),
        'reaction_terms': ' | '.join(reactions),
        'reaction_groups': ' | '.join(label_reactions(reactions)),
        'reported_outcomes': ' | '.join(outcomes),
        'powder_named': any(POWDER.search(x) for x in suspect),
        'n_suspect_products': len(suspect),
        'n_reaction_terms': len(reactions),
    }


def prepare(zip_path: str | Path, out_dir: Path=OUT) -> tuple[pd.DataFrame, dict]:
    out_dir.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        json_names = [name for name in archive.namelist() if name.endswith('.json')]
        if len(json_names) != 1:
            raise ValueError('Expected exactly one JSON file in this openFDA ZIP')
        with archive.open(json_names[0]) as f:
            raw = json.load(f)
    items = raw['results']
    rows = [normalize_report(r) for r in items]
    df = pd.DataFrame(rows)
    dupes = int(df['report_id'].duplicated().sum())
    if dupes:
        # select the most recent report version only; no silent row inflation
        df = df.drop_duplicates(subset='report_id',keep='last').copy()
    df['received_date'] = pd.to_datetime(df['received_date'],errors='coerce')
    bad_date = int(df['received_date'].isna().sum())
    df = df[df['received_date'].notna()].copy()
    df['received_date'] = df['received_date'].dt.strftime('%Y-%m-%d')
    df.to_csv(out_dir/'cosmetic_cases.csv.gz',index=False,compression='gzip',encoding='utf-8')
    info = {
        'source': 'openFDA Cosmetic Adverse Events bulk JSON',
        'source_url': 'https://open.fda.gov/apis/cosmetic/event/download/',
        'source_last_updated':raw.get('meta',{}).get('last_updated','unknown'),
        'raw_records':len(items),
        'unique_case_records':len(df),
        'duplicate_report_ids':dupes,
        'invalid_initial_received_dates':bad_date,
        'date_min':df['received_date'].min(),
        'date_max':df['received_date'].max(),
        'powder_name_cases':int(df['powder_named'].sum()),
        'powder_name_share':round(float(df['powder_named'].mean()),5),
        'limitations':[
            'Spontaneous reports do not establish causal attribution.',
            'No denominator: counts cannot become incidence or safety risk rates.',
            'Powder-name flag is keyword-based and includes non-talc powders.',
            'A report may list multiple suspect products and multiple reaction categories.',
            'Reporting laws, reporting volume, and public attention change over time.'
        ]
    }
    (out_dir/'source_info.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    return df,info

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--zip',required=True)
    args=parser.parse_args()
    frame,info=prepare(args.zip)
    print(json.dumps(info,ensure_ascii=False,indent=2))
