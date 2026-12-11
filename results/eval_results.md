| metric | value |
|---|---|
| documents | 8 |
| field recall | 0.96 |
| field precision | 0.98 |
| routing accuracy | 1.00 |
| auto-approved / sent to review | 5 / 3 |
| wrong auto-approvals | 0 |

| document | expected | actual | all fields correct |
|---|---|---|---|
| inv_001.txt | auto_approved | auto_approved | yes |
| inv_002.txt | auto_approved | auto_approved | yes |
| inv_003.txt | auto_approved | auto_approved | yes |
| inv_004.txt | needs_review | needs_review | yes |
| inv_005.txt | needs_review | needs_review | yes |
| inv_006.txt | auto_approved | auto_approved | yes |
| inv_007.txt | needs_review | needs_review | no |
| inv_008.txt | auto_approved | auto_approved | yes |
