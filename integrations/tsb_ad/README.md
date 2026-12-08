# OptiStreamAI detector for TSB-AD

Adapter that runs the OptiStreamAI day-ahead trend method inside the
[TSB-AD](https://github.com/TheDatumOrg/TSB-AD) time-series anomaly detection
benchmark (Liu and Paparrizos, NeurIPS 2024).

- `OptiStreamAI.py` goes to `TSB_AD/models/` in a TSB-AD checkout.
- `tsb_ad_integration.patch` adds the model file, the runner in
  `TSB_AD/model_wrapper.py` (semi-supervised pool) and the hyper-parameters in
  `TSB_AD/HP_list.py`. Apply with `git am` on TSB-AD `main`.

Run one detector on the univariate benchmark from a TSB-AD checkout:

```bash
python -m TSB_AD.main --AD_Name OptiStreamAI
python benchmark_exp/Run_Detector_U.py --AD_Name OptiStreamAI
```

Differences from the product version are documented at the top of
`OptiStreamAI.py`. Status: work in progress, not yet evaluated on the full
benchmark.
