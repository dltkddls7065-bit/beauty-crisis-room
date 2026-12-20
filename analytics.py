"""Bias-aware reporting-signal analytics, NOT product-safety predictions.

The unsupervised model learns unusual monthly REPORTING patterns. It does not
measure population incidence, identify defective products, or assess causality.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

BASE = Path(__file__).resolve().parent
CATEGORIES = [
 '피부 자극·발적','가려움·과민반응','화상·수포','탈모·모발',
 '부종','안구·눈가','종양 언급(인과 미확인)','기타·미분류'
]
FEATURES = ['log_ratio','scaled_change','yoy_log','month_sin','month_cos']
BASE_START = '2017-01-01'
TRAIN_FROM='2018-01-01'
TRAIN_TO='2022-12-01'
# Raw data end on Aug 29 2025. Incomplete final month deliberately excluded.
LAST_COMPLETE_MONTH='2025-07-01'


def load_cases(file: str | Path = BASE/'data'/'cosmetic_cases.csv.gz') -> pd.DataFrame:
    df=pd.read_csv(file, compression='gzip', low_memory=False,
                   dtype={'report_id':str,'report_type':str,'suspect_products':str,'reaction_terms':str,'reaction_groups':str,'reported_outcomes':str})
    df['received_date']=pd.to_datetime(df['received_date'],errors='coerce')
    df['powder_named']=df['powder_named'].astype(bool)
    for c in ('suspect_products','reaction_terms','reaction_groups','reported_outcomes'):
        df[c]=df[c].fillna('')
    return df


def filter_cases(df:pd.DataFrame,cohort:str='파우더 명칭 제외', types:list[str]|None=None,
                 product_query:str='', start_date:str|None=None, end_date:str|None=None)->pd.DataFrame:
    mask=pd.Series(True,index=df.index)
    if cohort=='파우더 명칭 제외': mask &= ~df['powder_named']
    elif cohort=='파우더 명칭 포함': mask &= df['powder_named']
    if types is not None: mask &= df['report_type'].isin(types)
    if product_query.strip():
        # literal substring; no regex injection and no cross-product inference
        mask &= df['suspect_products'].str.contains(product_query.strip(),case=False,regex=False,na=False)
    if start_date:mask &= df['received_date']>=pd.Timestamp(start_date)
    if end_date:mask &= df['received_date']<=pd.Timestamp(end_date)
    return df.loc[mask].copy()


def monthly_counts(df:pd.DataFrame,start:str=BASE_START,end:str=LAST_COMPLETE_MONTH) ->pd.DataFrame:
    months=pd.date_range(start,end,freq='MS')
    if df.empty:
        events=pd.DataFrame(columns=['month','category','report_id'])
    else:
        keep=df[['report_id','received_date','reaction_groups']].copy()
        keep['month']=keep['received_date'].dt.to_period('M').dt.to_timestamp()
        keep=keep[(keep['month']>=months[0])&(keep['month']<=months[-1])]
        keep['category']=keep['reaction_groups'].str.split(' | ',regex=False)
        events=keep.explode('category').drop_duplicates(['month','category','report_id'])
    counts=events.groupby(['month','category'])['report_id'].nunique() if len(events) else pd.Series(dtype=int)
    full=pd.MultiIndex.from_product([months,CATEGORIES],names=['month','category'])
    grid=counts.reindex(full,fill_value=0).rename('n_cases').reset_index()
    return grid


def signal_features(grid:pd.DataFrame)->pd.DataFrame:
    z=grid.sort_values(['category','month']).reset_index(drop=True).copy()
    g=z.groupby('category',sort=False)['n_cases']
    z['baseline_6m']=g.transform(lambda x:x.shift(1).rolling(6,min_periods=4).mean())
    z['prior_year']=g.shift(12)
    # Clipping keeps a one-off count explosion from numerically dominating features.
    z['ratio']=(z['n_cases']+1)/(z['baseline_6m']+1)
    z['log_ratio']=np.log(z['ratio']).clip(-3.5,3.5)
    z['scaled_change']=((z['n_cases']-z['baseline_6m'])/np.sqrt(z['baseline_6m']+1)).clip(-12,12)
    z['yoy_log']=np.log((z['n_cases']+1)/(z['prior_year']+1)).clip(-3.5,3.5)
    z['month_sin']=np.sin(z['month'].dt.month*2*np.pi/12)
    z['month_cos']=np.cos(z['month'].dt.month*2*np.pi/12)
    return z


@dataclass
class SignalResult:
    all_months:pd.DataFrame
    evaluated:pd.DataFrame
    train_count:int
    trained:bool
    reason:str


def detect_signals(monthly:pd.DataFrame,contamination:float=.07)->SignalResult:
    """Fit fixed historical period, score FUTURE months. Never train on held-out data.

    Positive forest decision means normal. Negative means anomalous. For
    business alerts we further require positive count growth and >=3 cases.
    """
    feats=signal_features(monthly)
    valid=feats['baseline_6m'].notna() & feats['prior_year'].notna()
    train=feats.loc[valid & feats['month'].between(TRAIN_FROM,TRAIN_TO)]
    evaluated=feats.loc[valid & (feats['month']>TRAIN_TO)].copy()
    # Not enough meaningful historical data for a product-specific analysis.
    nonzero=int((train['n_cases']>0).sum())
    if len(train)<100 or nonzero<70:
        evaluated['anomaly_score']=np.nan
        evaluated['is_outlier']=False
        evaluated['review_signal']=False
        return SignalResult(feats,evaluated,len(train),False,
              f'학습용 월별 관측치 중 신고가 1건 이상인 구간이 {nonzero}개라 모델 학습을 보류했습니다(최소 70개).')
    scaler=RobustScaler().fit(train[FEATURES].to_numpy())
    model=IsolationForest(n_estimators=220,contamination=contamination,
                          max_samples=min(len(train),256),random_state=42,n_jobs=-1)
    model.fit(scaler.transform(train[FEATURES].to_numpy()))
    evaluated['anomaly_score']=-model.decision_function(scaler.transform(evaluated[FEATURES].to_numpy()))
    evaluated['is_outlier']=evaluated['anomaly_score']>0
    # Strict positive growth reduces alerts about disappearing reports.
    evaluated['review_signal']=(evaluated['is_outlier'] & (evaluated['n_cases']>=3)
                                & (evaluated['ratio']>=1.3))
    return SignalResult(feats,evaluated,len(train),True,'')


def top_signals(result:SignalResult,months_back:int=12)->pd.DataFrame:
    scored=result.evaluated
    if scored.empty or not result.trained:return scored.iloc[0:0].copy()
    cutoff=scored['month'].max()-pd.DateOffset(months=months_back-1)
    out=scored.loc[scored['review_signal'] & (scored['month']>=cutoff)].copy()
    out['priority_score']=(out['anomaly_score'].clip(lower=0)
                            *np.log1p(out['n_cases'])*np.log1p(out['ratio'].clip(lower=1))).round(3)
    return out.sort_values(['priority_score','month'],ascending=[False,False])


def triage_queue(df:pd.DataFrame, signals:pd.DataFrame, capacity:int=15)->pd.DataFrame:
    """Recommend case RECORDS for human reading, NOT personal medical risk.

    Case priority inherits category-month *reporting anomaly*, not an
    assessment of individual severity. One case may match multiple groups.
    """
    if df.empty or signals.empty:return pd.DataFrame()
    candidates=[]
    for row in signals.itertuples(index=False):
        start=pd.Timestamp(row.month);end=start+pd.offsets.MonthEnd(1)
        sub=df[(df['received_date']>=start)&(df['received_date']<=end)].copy()
        sub=sub[sub['reaction_groups'].str.split(' | ',regex=False).apply(lambda cats:row.category in cats)]
        if sub.empty:continue
        sub['signal_category']=row.category
        sub['signal_month']=start.strftime('%Y-%m')
        sub['queue_score']=row.priority_score
        sub['reason']=f'{row.category}: 해당 월 신고 {int(row.n_cases)}건 / 이전 6개월 평균 {row.baseline_6m:.1f}건'
        candidates.append(sub)
    if not candidates:return pd.DataFrame()
    cand=pd.concat(candidates,ignore_index=True)
    cand=cand.sort_values(['queue_score','received_date'],ascending=False).drop_duplicates('report_id')
    return cand.head(capacity)[['report_id','received_date','suspect_products','reaction_terms','signal_category','signal_month','queue_score','reason']].reset_index(drop=True)


def data_audit(df:pd.DataFrame)->dict:
    total=len(df)
    return dict(total=total,powder=int(df['powder_named'].sum()),
                non_powder=int((~df['powder_named']).sum()),
                suspect_missing=int((df['suspect_products']=='').sum()),
                unique_ids=int(df['report_id'].nunique()),
                multi_product=int((df['n_suspect_products']>1).sum()),
                multi_category=int(df['reaction_groups'].str.contains(' | ',regex=False).sum()),
                first=df['received_date'].min(),last=df['received_date'].max())


def stress_test(result:SignalResult,contamination:float=.07,seed:int=42)->dict:
    """Synthetic +200% surge sensitivity: NOT empirical predictive accuracy.

    Refit on unchanged pre-2023 train data. Perturb 20 heldout rows with >=5
    records, recompute feature history, and measure how many injected surges
    are flagged. Test measures sensitivity to a known synthetic manipulation.
    """
    grid=result.all_months[['month','category','n_cases']].copy()
    feat=result.all_months
    if not result.trained: return dict(n=0,ai_detected=0,simple_detected=0)
    held=feat[(feat['month']>TRAIN_TO)&(feat['n_cases']>=5)&(feat['baseline_6m']>=3)]
    if len(held)<10:return dict(n=0,ai_detected=0,simple_detected=0)
    sample=held.sample(min(24,len(held)),random_state=seed)[['month','category']]
    inject=grid.merge(sample.assign(is_injected=True),on=['month','category'],how='left')
    inject['is_injected']=(inject['is_injected']==True)  # NaN -> False without dtype coercion
    inject.loc[inject['is_injected'],'n_cases']=(inject.loc[inject['is_injected'],'n_cases']*3).astype(int)
    inj_result=detect_signals(inject[['month','category','n_cases']],contamination=contamination)
    new=inj_result.evaluated.merge(sample,on=['month','category'],how='inner')
    if not len(new):return dict(n=0,ai_detected=0,simple_detected=0)
    return dict(n=len(new),ai_detected=int(new['review_signal'].sum()),
                simple_detected=int(((new['ratio']>=2)&(new['n_cases']>=3)).sum()))
