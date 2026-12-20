"""Reproduce the key numbers and business-grade diagnostic figures.

Run: python run_analysis.py
Output: outputs/reporting_summary.json, outputs/ai_signals.csv,
        outputs/figure_bias.png, outputs/figure_signals.png
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib import font_manager
from analytics import load_cases, filter_cases, monthly_counts, detect_signals, top_signals, stress_test, data_audit

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'outputs';OUT.mkdir(exist_ok=True)
for name in ['NanumGothic','Noto Sans CJK KR']:
    if any(name in f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams['font.family']=name;break
plt.rcParams['axes.unicode_minus']=False
plt.rcParams['figure.facecolor']='#F8F9FD'


def main():
    all_cases=load_cases()
    non_powder=filter_cases(all_cases,'파우더 명칭 제외')
    model=detect_signals(monthly_counts(non_powder))
    selected=top_signals(model,12)
    stress=stress_test(model)
    audit=data_audit(all_cases)
    source=json.loads((ROOT/'data'/'source_info.json').read_text(encoding='utf-8'))
    report={
      'raw_report_count':audit['total'], 'unique_report_count':audit['unique_ids'],
      'powder_name_cases':audit['powder'], 'powder_name_share_pct':round(audit['powder']/audit['total']*100,2),
      'non_powder_cases':audit['non_powder'], 'cases_with_multiple_suspect_products':audit['multi_product'],
      'first_receipt':str(audit['first'].date()),'last_receipt':str(audit['last'].date()),
      'snapshot_date':source['source_last_updated'],
      'default_training_records_month_category':model.train_count,
      'evaluation_signal_count':int(model.evaluated['review_signal'].sum()),
      'last_12_month_signal_count':len(selected),
      'injected_stress_test':stress,
      'methodological_note':'Synthetic injection is not observed predictive accuracy; reporting count is not safety risk.',
    }
    (OUT/'reporting_summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    selected[['month','category','n_cases','baseline_6m','ratio','anomaly_score','priority_score']].to_csv(
        OUT/'ai_signals.csv',index=False,encoding='utf-8-sig')
    annual=(all_cases.assign(year=all_cases.received_date.dt.year)
            .query('year>=2015').groupby(['year','powder_named'])['report_id'].nunique().unstack(fill_value=0))
    fig,ax=plt.subplots(figsize=(11.8,4.9),dpi=160)
    years=annual.index.to_numpy();a=annual.get(False,pd.Series(0,index=years)).values
    b=annual.get(True,pd.Series(0,index=years)).values
    ax.bar(years,a,color='#44C7BD',label='파우더 명칭 제외');ax.bar(years,b,bottom=a,color='#EA6C90',label='파우더 명칭 포함')
    ax.set(title='FDA cosmetic 신고 구성 변화: 제품명 키워드 편중',xlabel='접수 연도',ylabel='고유 신고 건수')
    ax.legend(frameon=False);ax.grid(axis='y',alpha=.15);fig.tight_layout()
    fig.savefig(OUT/'figure_bias.png',dpi=180,bbox_inches='tight');plt.close(fig)

    sub=model.all_months[model.all_months.category.isin(['탈모·모발','피부 자극·발적'])].copy()
    sub=sub[(sub.month>='2023-01-01') & (sub.month<='2025-07-01')]
    fig,ax=plt.subplots(figsize=(11.8,4.9),dpi=160)
    for cat,color in [('탈모·모발','#EA6C90'),('피부 자극·발적','#6C87F4')]:
        rows=sub[sub.category==cat]
        ax.plot(rows.month,rows.n_cases,label=cat,color=color,lw=2.3)
    hits=selected[selected.category.isin(['탈모·모발','피부 자극·발적'])]
    if len(hits):ax.scatter(hits.month,hits.n_cases,marker='D',s=75,color='#B74649',label='검토 신호',zorder=5)
    ax.set(title='AI가 발견한 신고량 특이 구간 | 파우더 명칭 제외 표본',xlabel='접수 월',ylabel='월별 신고 건수')
    ax.legend(frameon=False);ax.grid(alpha=.15);fig.tight_layout()
    fig.savefig(OUT/'figure_signals.png',dpi=180,bbox_inches='tight');plt.close(fig)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print('TOP SIGNALS:\n',selected[['month','category','n_cases','baseline_6m','ratio']].to_string(index=False))

if __name__=='__main__':main()
