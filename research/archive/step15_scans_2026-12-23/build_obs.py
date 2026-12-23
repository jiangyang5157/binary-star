import os,sys,time,json
from src.pipeline.data import load_system_config
from src.pipeline.observation.config import load_observation_config
from src.stages import common
from src.stages.observation import run
import src.store.history as _history
_history.load_derived=lambda *a,**k: []
os.environ['DATA_ROOT']='data/research/sol_fut_15m_720d'
cfg=load_system_config(); cfg['data']['cross_assets']=[]; cfg['data']['root']='data/research/sol_fut_15m_720d'
obs_cfg=load_observation_config(); obs_cfg.setdefault('cross',{})['enabled']=False
# build full 720d grid despite 30d-only derived coverage
common._derived_ts_maps=lambda symbol,cfg: {}
ts=common.grid_ts('SOLUSDT',cfg,None,None,None)
print('grid',len(ts),ts[0] if ts else None,ts[-1] if ts else None,flush=True)
st=run('SOLUSDT',ts,cfg=cfg,obs_cfg=obs_cfg,write=True,log=False,workers=16)
print(json.dumps(st,default=str)[:1500],flush=True)
