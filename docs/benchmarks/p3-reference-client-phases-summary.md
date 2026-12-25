|Shape|Order|Engine|Wire p50/p95 (ms)|Total decode p50/p95|Connect median ms|Send→first recv|First→header parsed|Header parsed→body|Body→EOF|EOF→JSON decoded|
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
|bind_exists|0|oxigraph|2.418/10.617|2.505/10.912|0.080|2.162|0.030|0.034|0.008|0.087|
|bind_exists|0|triplebit|7.018/15.582|7.294/15.662|0.072|6.804|0.035|0.008|0.025|0.108|
|bind_exists|1|oxigraph|2.315/8.602|2.562/10.430|0.080|1.756|0.030|0.034|0.006|0.092|
|bind_exists|1|triplebit|6.037/18.229|6.874/19.001|0.070|5.694|0.037|0.011|0.089|0.104|
|point|0|oxigraph|1.860/5.189|2.006/5.729|0.105|1.358|0.028|0.028|0.007|0.068|
|point|0|triplebit|5.280/16.010|5.695/16.323|0.089|4.753|0.038|0.006|0.011|0.075|
|point|1|oxigraph|1.756/3.916|1.916/4.010|0.085|1.475|0.025|0.028|0.006|0.067|
|point|1|triplebit|5.113/12.550|5.387/14.044|0.087|4.705|0.037|0.006|0.012|0.088|
|range_hot|0|oxigraph|54.064/117.299|54.256/118.566|0.092|53.436|0.046|0.075|0.011|0.223|
|range_hot|0|triplebit|66.409/176.717|66.669/180.919|0.096|65.033|0.041|0.010|0.014|0.265|
|range_hot|1|oxigraph|51.744/97.304|52.214/98.754|0.092|50.692|0.046|0.071|0.011|0.216|
|range_hot|1|triplebit|61.328/209.888|61.854/215.127|0.075|61.161|0.042|0.013|0.045|0.311|
|trace|0|oxigraph|3.648/12.732|3.933/12.854|0.082|3.128|0.037|0.042|0.009|0.105|
|trace|0|triplebit|7.726/29.259|8.288/30.240|0.076|7.563|0.040|0.008|0.017|0.114|
|trace|1|oxigraph|2.949/12.274|3.197/13.974|0.076|2.291|0.029|0.038|0.007|0.125|
|trace|1|triplebit|6.675/29.566|7.133/29.839|0.063|6.498|0.039|0.010|0.012|0.118|

|Shape|Order|Engine|Start→send end|Send→first recv|First→header parsed|Header→body|Body→EOF|EOF→JSON decoded|
|---|---:|---|---:|---:|---:|---:|---:|---:|
|bind_exists|0|oxigraph|6.15%|81.69%|1.19%|1.42%|0.27%|3.30%|
|bind_exists|0|triplebit|1.52%|92.14%|0.53%|0.13%|0.43%|1.76%|
|bind_exists|1|oxigraph|6.65%|79.06%|1.22%|1.56%|0.25%|4.35%|
|bind_exists|1|triplebit|1.71%|89.17%|0.58%|0.15%|1.30%|1.86%|
|point|0|oxigraph|11.87%|75.14%|1.42%|1.52%|0.33%|4.42%|
|point|0|triplebit|2.67%|88.64%|0.67%|0.13%|0.18%|1.41%|
|point|1|oxigraph|9.08%|78.21%|1.35%|1.49%|0.31%|3.67%|
|point|1|triplebit|3.24%|90.40%|0.69%|0.16%|0.22%|2.05%|
|range_hot|0|oxigraph|0.32%|98.55%|0.09%|0.14%|0.02%|0.44%|
|range_hot|0|triplebit|0.22%|98.63%|0.07%|0.02%|0.02%|0.45%|
|range_hot|1|oxigraph|0.31%|98.39%|0.09%|0.13%|0.02%|0.45%|
|range_hot|1|triplebit|0.20%|98.45%|0.07%|0.02%|0.07%|0.52%|
|trace|0|oxigraph|3.92%|85.04%|0.93%|1.30%|0.22%|3.37%|
|trace|0|triplebit|1.71%|92.36%|0.51%|0.14%|0.20%|1.69%|
|trace|1|oxigraph|4.80%|81.70%|0.98%|1.36%|0.21%|4.59%|
|trace|1|triplebit|1.54%|93.65%|0.53%|0.14%|0.21%|1.89%|

|Shape|Order|Engine|Framing (counts)|Body bytes (range)|Response wire bytes (range)|Recv calls incl EOF (range)|
|---|---:|---|---|---:|---:|---:|
|bind_exists|0|oxigraph|{'chunked': 50}|1164–1164|1299–1299|2–2|
|bind_exists|0|triplebit|{'content-length': 50}|1164–1164|1377–1377|2–3|
|bind_exists|1|oxigraph|{'chunked': 50}|1164–1164|1299–1299|2–2|
|bind_exists|1|triplebit|{'content-length': 50}|1164–1164|1377–1377|2–3|
|point|0|oxigraph|{'chunked': 50}|144–144|273–273|2–2|
|point|0|triplebit|{'content-length': 50}|144–144|356–356|2–3|
|point|1|oxigraph|{'chunked': 50}|144–144|273–273|2–2|
|point|1|triplebit|{'content-length': 50}|144–144|356–356|2–3|
|range_hot|0|oxigraph|{'chunked': 50}|10023–10023|10208–10208|2–2|
|range_hot|0|triplebit|{'content-length': 50}|10023–10023|10237–10237|2–3|
|range_hot|1|oxigraph|{'chunked': 50}|10023–10023|10208–10208|2–2|
|range_hot|1|triplebit|{'content-length': 50}|10023–10023|10237–10237|2–3|
|trace|0|oxigraph|{'chunked': 50}|2381–2381|2523–2523|2–2|
|trace|0|triplebit|{'content-length': 50}|2381–2381|2594–2594|2–3|
|trace|1|oxigraph|{'chunked': 50}|2381–2381|2523–2523|2–2|
|trace|1|triplebit|{'content-length': 50}|2381–2381|2594–2594|2–3|
