# V5 startup validation and resubmission

Official server constructed at 97.537 seconds. Fallback endpoint latency 0.006365 seconds. Both real models warmed and the hybrid endpoint smoke passed.

Submitted frozen notebook version 2; reference 60647540.

This confirms submission acceptance, not successful scoring. Check the single-submission endpoint for error_description and score.

```text
Submission Ref:  60647540
Status:          PENDING
Public Score:    
Private Score:   
Description:     V5: early inference server, background Qwen/CLEF loading, validated startup fallback and hybrid handoff; unchanged function player
Submission Date: 2026-12-29 04:52:56.533000
```

Official result: submission 60647540 scored **0.255 public**, with no reported inference server error. Private score unavailable. This is 0.174 below the source notebook's reported 0.429; the original baseline was not rerun under matched conditions, so this does not isolate the effect of CLEF or estimate a causal regression. User reports rank in the 2000s; rank not independently verified.
