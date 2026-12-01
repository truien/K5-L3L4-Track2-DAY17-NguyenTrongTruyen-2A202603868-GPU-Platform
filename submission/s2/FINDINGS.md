# S2 – Experimental Findings

## 1. So sánh dự đoán với kết quả Matrix

### 1.1. Môi trường thực nghiệm

- Operating System: Windows 11.
- Python: 3.12.10.
- CPU logical cores: 16.
- Number of workers: 8.

Thực nghiệm so sánh ba phương pháp xử lý đồng thời:

- Threads (Multithreading).
- Processes (Multiprocessing).
- Async (Asynchronous programming).

Ba workload được sử dụng:

- W1 – Route Cost: công việc tính toán.
- W2 – Checksum: công việc tính checksum.
- W3 – Remote Call: công việc có thời gian chờ I/O.

### 1.2. Kết quả Matrix

| Workload | Sequential (s) | Threads (s) | Processes (s) | Async (s) |
|---|---:|---:|---:|---:|
| W1 – Route Cost | 3,230 | 3,203 | 1,294 | 3,052 |
| W2 – Checksum | 2,297 | 0,296 | 0,878 | 2,327 |
| W3 – Remote Call | 7,042 | 0,832 | 1,505 | 0,895 |

Speedup được tính theo công thức:

`Speedup = Sequential time / Parallel time`

| Workload | Threads | Processes | Async |
|---|---:|---:|---:|
| W1 – Route Cost | 1,01x | 2,50x | 1,06x |
| W2 – Checksum | 7,77x | 2,62x | 0,99x |
| W3 – Remote Call | 8,46x | 4,68x | 7,87x |

### 1.3. So sánh với dự đoán ban đầu

Bản [predictions.yaml](predictions.yaml) đã được lưu trong commit `76c99cf` trước khi đo Matrix, với `n_workers: 8`. Hash của file khớp trường `predictions_sha` trong [matrix.json](../../results/s2/matrix.json).

| Workload | Method | Prediction | Actual speedup |
|---|---|---:|---:|
| W1 | Threads | 0,9x | 1,01x |
| W1 | Processes | 3,0x | 2,50x |
| W1 | Async | 1,0x | 1,06x |
| W2 | Threads | 4,0x | 7,77x |
| W2 | Processes | 2,5x | 2,62x |
| W2 | Async | 1,0x | 0,99x |
| W3 | Threads | 7,0x | 8,46x |
| W3 | Processes | 5,0x | 4,68x |
| W3 | Async | 7,5x | 7,87x |

Dự đoán đúng xu hướng phương pháp phù hợp: Processes cho W1 và Threads cho W2; Threads/Async giúp rõ với W3. Sai lệch lớn nhất là W2/Threads, đạt 7,77x so với dự đoán 4,0x. W1/Processes đạt 2,50x, thấp hơn dự đoán 3,0x; W3/Processes đạt 4,68x, thấp hơn dự đoán 5,0x. Các mục 1.4–1.6 giải thích những sai lệch này dựa trên đặc điểm workload và chi phí thực thi.

Không chỉnh sửa file dự đoán sau khi thực nghiệm nhằm đảm bảo tính trung thực và khả năng tái lập của kết quả.

### 1.4. Phân tích W1 – Route Cost

W1 là workload thiên về tính toán (CPU-bound).

| Method | Speedup |
|---|---:|
| Threads | 1,01x |
| Processes | 2,50x |
| Async | 1,06x |

Multiprocessing là phương pháp hiệu quả nhất đối với W1.

Threads gần như không cải thiện hiệu năng so với Sequential. Một nguyên nhân phù hợp với kết quả này là Global Interpreter Lock (GIL) trong CPython 3.12.

GIL giới hạn việc nhiều thread thực thi Python bytecode đồng thời trong cùng một interpreter. Vì vậy, đối với công việc tính toán chủ yếu bằng Python thuần, tăng số thread không nhất thiết giúp tận dụng nhiều CPU core.

Multiprocessing sử dụng các process riêng biệt. Mỗi process có interpreter và GIL riêng, cho phép công việc tính toán được thực hiện song song trên nhiều CPU core.

Async cũng không cải thiện đáng kể hiệu năng vì workload thiên về tính toán không có nhiều thời gian chờ I/O để event loop chuyển sang xử lý tác vụ khác.

Kết quả phù hợp với đặc điểm của workload CPU-bound.

### 1.5. Phân tích W2 – Checksum

| Method | Speedup |
|---|---:|
| Threads | 7,77x |
| Processes | 2,62x |
| Async | 0,99x |

Threads đạt hiệu năng cao nhất đối với W2, giảm thời gian thực thi từ 2,297 giây xuống 0,296 giây.

Kết quả này cho thấy không phải mọi workload tính toán đều bị GIL giới hạn theo cùng một cách.

Trong [workloads.py](../../lab/s2/workloads.py), W2 gọi `hashlib.sha256` và `update` trên khối 1 MiB. Theo [tài liệu hashlib của Python 3.12](https://docs.python.org/3.12/library/hashlib.html), GIL được nhả khi một lần gọi constructor hoặc `update` nhận hơn 2047 byte. Vì vậy, W2 có cơ chế cho phép nhiều thread tính hash song song; điều này phù hợp với speedup đo được.

Processes vẫn cải thiện hiệu năng nhưng không đạt kết quả tốt như Threads.

Một giả thuyết là Multiprocessing phát sinh thêm chi phí:

- Khởi tạo process.
- Serialize và deserialize dữ liệu.
- Truyền dữ liệu giữa các process.
- Điều phối và thu thập kết quả.

Threads có thể chia sẻ bộ nhớ trong cùng process, từ đó tránh được một phần chi phí này.

Async không cải thiện hiệu năng vì bản thân việc sử dụng async không giúp các phép tính đồng bộ chạy song song trên nhiều CPU core.

Mã nguồn cho thấy mỗi task chỉ truyền seed dạng số nguyên; khối dữ liệu hash được tạo trong từng process, không truyền toàn bộ 160 MiB qua IPC cho mỗi task. Cơ chế nhả GIL được xác nhận từ mã nguồn và tài liệu; mức đóng góp cụ thể của spawn, serialize và điều phối vào thời gian đo vẫn cần profiling để xác định.

### 1.6. Phân tích W3 – Remote Call

| Method | Speedup |
|---|---:|
| Threads | 8,46x |
| Processes | 4,68x |
| Async | 7,87x |

W3 là workload thiên về chờ I/O (I/O-bound).

Trong quá trình gọi dịch vụ từ xa, chương trình thường phải chờ dữ liệu hoặc phản hồi thay vì liên tục sử dụng CPU.

Threads cho phép nhiều công việc chờ I/O đồng thời. Trong khi một thread đang chờ phản hồi, thread khác có thể tiếp tục thực hiện công việc.

Async sử dụng event loop để chuyển sang xử lý các coroutine khác khi một coroutine đang chờ I/O. Do đó, Async cũng đạt speedup cao.

Multiprocessing cải thiện hiệu năng nhưng phát sinh chi phí quản lý nhiều process, trong khi workload này không nhất thiết cần nhiều CPU core để tính toán.

Threads đạt 8,46x với 8 worker. Mức speedup hơi vượt quá số worker có thể liên quan đến biến động thời gian đo, điều kiện thực nghiệm hoặc sự khác biệt trong chi phí xử lý giữa các phương pháp. Không nên xem đây là bằng chứng rằng hiệu năng sẽ tiếp tục tăng tuyến tính.

### 1.7. Kết luận từ Matrix

| Loại workload | Phương pháp phù hợp nhất trong thực nghiệm |
|---|---|
| W1 – CPU-bound Python computation | Processes |
| W2 – Checksum | Threads |
| W3 – I/O-bound | Threads, Async |

Không có một phương pháp concurrency tốt nhất cho mọi loại workload.

Việc lựa chọn Threads, Processes hoặc Async phải dựa trên tính chất công việc, ảnh hưởng của GIL, chi phí điều phối và kết quả benchmark thực tế.

## 2. Process Scaling và định luật Amdahl

### 2.1. Kết quả thực nghiệm

Thực nghiệm W1 sử dụng Multiprocessing với số lượng process tăng dần.

| Processes | Execution time (s) | Speedup | Parallel efficiency |
|---:|---:|---:|---:|
| 1 | 3,733 | 1,00x | 100% |
| 2 | 2,237 | 1,67x | 83,4% |
| 4 | 1,494 | 2,50x | 62,5% |
| 8 | 1,229 | 3,04x | 38,0% |

Khi tăng từ 1 process lên 8 process:

`Speedup = 3,733 / 1,229 ≈ 3,04x`

Thời gian thực thi giảm khoảng 67,1%.

Tuy nhiên, sử dụng 8 process chỉ giúp chương trình nhanh hơn khoảng 3,04 lần thay vì 8 lần.

### 2.2. Định luật Amdahl

Định luật Amdahl mô tả giới hạn tăng tốc của chương trình khi chỉ một phần công việc có thể được song song hóa.

Công thức:

`S(N) = 1 / (s + (1 - s) / N)`

Trong đó:

- S(N): Speedup khi sử dụng N process.
- N: Số process.
- s: Tỷ lệ công việc không thể được song song hóa theo mô hình.
- 1 - s: Tỷ lệ công việc có thể được song song hóa.

Từ kết quả thực nghiệm:

- N = 8.
- S ≈ 3,04.

Suy ra:

`1 / S = s + (1 - s) / N`

`N / S = N × s + 1 - s`

`s = (N / S - 1) / (N - 1)`

Thay số:

`s = (8 / 3,04 - 1) / 7`

`s ≈ 0,233` khi chỉ sử dụng điểm N = 8 và speedup đã làm tròn 3,04.

Để ước lượng từ toàn bộ đường scaling, fit bình phương tối thiểu trên thời gian chuẩn hóa của N = 2, 4, 8 trong [scale_w1_processes.json](../../results/s2/scale_w1_processes.json):

`T(N) / T(1) = s + (1 - s) / N`

Đặt `x(N) = 1 - 1/N` và `y(N) = T(N)/T(1) - 1/N`, khi đó `s_fit = sum(x*y) / sum(x*x)`.

Sử dụng thời gian gốc trong JSON cho kết quả `s_fit ≈ 0,216059`, làm tròn thành 0,216. Các tỷ lệ và giới hạn tăng tốc bên dưới dùng hệ số fit này.

Như vậy, hệ số Amdahl ước tính:

- Effective serial fraction: khoảng 21,6%.
- Parallel fraction: khoảng 78,4%.

Hệ số 21,6% là tỷ lệ tuần tự hiệu dụng được suy ra từ thực nghiệm. Nó có thể phản ánh cả phần công việc tuần tự lẫn các chi phí phát sinh khi chạy song song, không nhất thiết là tỷ lệ chính xác của mã nguồn không thể song song hóa.

### 2.3. Vì sao 8 process không đạt speedup 8x?

Các yếu tố có thể giới hạn khả năng tăng tốc gồm:

- Một phần chương trình phải thực hiện tuần tự.
- Chi phí khởi tạo và quản lý process.
- Chi phí serialize và truyền dữ liệu giữa các process.
- Chi phí đồng bộ và tổng hợp kết quả.
- Tranh chấp tài nguyên CPU, cache và memory bandwidth.
- Sự mất cân bằng khối lượng công việc giữa các process.

Các yếu tố này làm cho hiệu quả sử dụng thêm process giảm dần.

Từ 1 lên 2 process, thời gian giảm từ 3,733 xuống 2,237 giây.

Từ 4 lên 8 process, mặc dù số process tăng gấp đôi, thời gian chỉ giảm từ 1,494 xuống 1,229 giây.

Đây là hiện tượng diminishing returns.

### 2.4. Giới hạn tăng tốc lý thuyết

Khi số lượng process tiến tới vô hạn, định luật Amdahl cho:

`S(max) = 1 / s`

`S(max) ≈ 1 / 0,216 ≈ 4,63x`

Theo mô hình Amdahl với hệ số đã ước tính, giới hạn tăng tốc lý thuyết là khoảng 4,63 lần.

Đây không phải kết quả benchmark thực tế và không đảm bảo rằng hệ thống sẽ đạt được mức tăng tốc này. Khi số process tăng, chi phí điều phối và tranh chấp tài nguyên cũng có thể tăng.

### 2.5. Bài học từ Process Scaling

Tăng số lượng process có thể cải thiện hiệu năng, nhưng lợi ích không tăng tuyến tính theo số process.

Việc lựa chọn số worker phải cân bằng giữa thời gian thực thi, hiệu quả sử dụng tài nguyên và chi phí vận hành.

Thay vì luôn sử dụng số lượng process tối đa, cần lựa chọn cấu hình phù hợp dựa trên kết quả thực nghiệm.

## 3. So sánh CPU-based và Queue-based Autoscaling

### 3.1. Kết quả mô phỏng

Hai chính sách autoscaling được đánh giá trên cùng seed mô phỏng và cùng cold start lấy từ kết quả S1.

- Simulation seed: 1341.
- Cold start: 0,321164207 giây.
- Tổng số task được phục vụ: 1.853.

Nguồn: [autoscale_cpu_sim.json](../../results/s2/autoscale_cpu_sim.json) và [autoscale_queue_sim.json](../../results/s2/autoscale_queue_sim.json). SLO chờ trong mô phỏng S2 là 2 giây; kết quả này chưa xác nhận SLO HTTP đầu-cuối 200 ms của S3.

| Metric | CPU Policy | Queue Policy |
|---|---:|---:|
| P95 waiting time | 150 s | 2 s |
| SLO violation rate | 93,31% | 0% |
| Worker-seconds | 235 | 455 |
| Late task-seconds | 135.389 | 0 |
| Simulation cost | 27.312,8 | 455 |
| Scale changes | 0 | 6 |
| Served tasks | 1.853 | 1.853 |

### 3.2. CPU-based Autoscaling

CPU-based autoscaling sử dụng mức sử dụng CPU làm tín hiệu để quyết định tăng hoặc giảm số lượng worker.

Trong thực nghiệm:

- Chính sách không thực hiện lần scale nào.
- P95 waiting time đạt 150 giây.
- Tỷ lệ vi phạm SLO khoảng 93,31%.
- Tổng thời gian task bị trễ đạt 135.389 task-seconds.

Một hạn chế của CPU-based autoscaling là mức sử dụng CPU không phải lúc nào cũng phản ánh chính xác lượng công việc đang chờ xử lý.

Đối với các hệ thống sử dụng GPU inference hoặc có workload phụ thuộc vào I/O, CPU có thể không đạt ngưỡng autoscaling mặc dù hàng đợi đang tăng.

Kết quả mô phỏng cho thấy CPU policy trong kịch bản này không phản ứng hiệu quả với tải. Tuy nhiên, chưa thể kết luận mọi chính sách CPU-based autoscaling đều hoạt động kém trong mọi hệ thống.

### 3.3. Queue-based Autoscaling

Queue-based autoscaling sử dụng số lượng task đang chờ trong hàng đợi làm tín hiệu điều chỉnh số lượng worker.

Khi hàng đợi tăng, hệ thống có thể tăng worker để xử lý công việc nhanh hơn. Khi hàng đợi giảm, số worker có thể được giảm xuống nhằm tiết kiệm tài nguyên.

Trong thực nghiệm:

- Chính sách thực hiện 6 lần thay đổi scale.
- P95 waiting time giảm xuống 2 giây.
- Không có task vi phạm SLO.
- Late task-seconds bằng 0.

Mức cải thiện P95 waiting time:

`150 / 2 = 75x`

Tỷ lệ giảm thời gian chờ:

`(150 - 2) / 150 × 100% = 98,67%`

Queue policy phản ứng hiệu quả hơn với lượng công việc đang chờ trong kịch bản mô phỏng.

### 3.4. Vì sao Queue Policy sử dụng nhiều worker-seconds hơn nhưng tổng cost thấp hơn?

Worker-seconds là tổng thời gian hoạt động tích lũy của các worker.

Queue policy sử dụng 455 worker-seconds, trong khi CPU policy sử dụng 235 worker-seconds.

Mức tăng tài nguyên:

`(455 - 235) / 235 × 100% ≈ 93,62%`

Mặc dù sử dụng nhiều tài nguyên hơn, Queue policy có tổng cost thấp hơn đáng kể vì cost mô phỏng không chỉ bao gồm chi phí worker mà còn bao gồm penalty do task bị trễ.

Công thức cost được quy định trong [sim.py](../../lab/s2/sim.py), với `SLO_WAIT_S = 2.0` và `LATE_WEIGHT = 0.2`:

`Cost = Worker-seconds + 0,2 × Late task-seconds`

Đối với CPU policy:

`Cost = 235 + 0,2 × 135.389`

`Cost = 235 + 27.077,8`

`Cost = 27.312,8`

Đối với Queue policy:

`Cost = 455 + 0,2 × 0`

`Cost = 455`

Queue policy sử dụng thêm 220 worker-seconds nhưng loại bỏ được 27.077,8 đơn vị chi phí do task bị trễ.

Tổng chi phí giảm:

`27.312,8 - 455 = 26.857,8`

Tỷ lệ tiết kiệm:

`(27.312,8 - 455) / 27.312,8 × 100% ≈ 98,33%`

Như vậy, Queue policy có tổng cost thấp hơn khoảng 60,03 lần so với CPU policy.

Hệ số penalty 0,2 là hằng số của mô phỏng. `Late task-seconds` là tổng `max(0, thời gian chờ - 2 giây)` trên các task. Chi phí trong thực nghiệm là đơn vị cost mô phỏng, không phải chi phí thực tế tính bằng USD.

### 3.5. Bài học từ Autoscaling

Sử dụng ít tài nguyên nhất không đồng nghĩa với tổng chi phí thấp nhất.

Một hệ thống có thể tiết kiệm tài nguyên tính toán nhưng gây ra thời gian chờ lớn, vi phạm SLO và làm tăng chi phí liên quan đến chất lượng dịch vụ.

Queue-based autoscaling phù hợp với workload trong thực nghiệm vì queue depth phản ánh trực tiếp lượng công việc chưa được xử lý.

Kết quả này là cơ sở để theo dõi queue depth và tuổi request trong S3. [Thiết kế S3 hiện tại](../s3/DESIGN.md) giữ một GPU warm, chưa cấu hình autoscale GPU; khi hàng đợi quá tải sẽ áp dụng backpressure, cảnh báo và đánh giá tăng capacity. API có HPA theo CPU, cần load test để xác nhận tín hiệu này phù hợp với chi phí tiền xử lý thực tế.

Tuy nhiên, kết quả hiện tại đến từ mô phỏng, không phải một Kubernetes cluster hoặc dịch vụ production thực tế. Khi triển khai, cần tiếp tục kiểm chứng các ngưỡng autoscaling, cold start, throughput, latency và chi phí vận hành.

Từ toàn bộ thực nghiệm S2, có thể rút ra ba bài học chính:

1. Phương pháp concurrency phải phù hợp với đặc điểm của workload.
2. Tăng số lượng worker không đảm bảo hiệu năng tăng tuyến tính.
3. Autoscaling cần tối ưu đồng thời chi phí tài nguyên và chất lượng dịch vụ, thay vì chỉ tối thiểu hóa số worker.
