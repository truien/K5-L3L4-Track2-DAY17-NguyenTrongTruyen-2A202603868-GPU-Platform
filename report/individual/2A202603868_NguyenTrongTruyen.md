# Báo cáo cá nhân · Lab 17: Từ một GPU đến một cụm

> Báo cáo được tổng hợp với sự hỗ trợ của ChatGPT/Codex từ code và bằng chứng trong repo. Học viên cần đọc lại, xác nhận nội dung và chuẩn bị giải thích các số liệu khi vấn đáp. Phạm vi AI hỗ trợ được ghi tại mục 6.

## 1. Thông tin học viên

- Họ và tên: Nguyễn Trọng Truyền.
- MSSV: 2A202603868.
- Lớp: H202.
- Ngày học Day17: 01/12/2026.
- Repo bài nộp: [K5-L3L4-Track2-DAY17-NguyenTrongTruyen-2A202603868-GPU-Platform](https://github.com/truien/K5-L3L4-Track2-DAY17-NguyenTrongTruyen-2A202603868-GPU-Platform).
- Môi trường S1: Google Colab, Tesla T4, Python 3.13.16, driver 580.82.07, PyTorch 2.14.1+cu130, CUDA build 13.0; xem [env.json](../../results/env.json).
- Môi trường S2: Windows 11, Python 3.12.10, CPU có 16 luồng logic, chọn 8 worker; kiểm tra Python, spawn và IO đều đạt trong [local.json](../../results/local.json).
- Nguồn S1: benchmark thực tế trên phiên GPU Colab của học viên, có `valid: true`. MSSV dùng chung trên Colab và laptop được lưu trong [student.txt](../../submission/student.txt).

## 2. Tóm tắt cách làm

Phần S1 bắt đầu bằng benchmark và profile trên GPU trước khi tối ưu. Profile baseline ghi nhận thời gian chờ dữ liệu khoảng 9,24 ms và truyền dữ liệu cộng tính toán khoảng 23,82 ms mỗi bước được profile. Các lượt thử thay đổi DataLoader workers, batch inference, AMP, channels-last và cuDNN. Sau khi so sánh throughput, latency, cold start và các guard, lượt `workers0_amp_cl` được chọn để export.

Phần S2 lưu dự đoán trước khi chạy matrix, sửa lỗi pickle/spawn và bổ sung async có giới hạn concurrency. Sau đó đo scaling W1, sửa sharding để mỗi kiện chỉ thuộc một worker và so sánh policy CPU với policy dựa trên hàng đợi. S3 sử dụng các bằng chứng này để thiết kế dịch vụ phân loại ảnh cho 100 trạm, đồng thời tách rõ số đo lab và giả định phục vụ online.

Code và bằng chứng CP1–CP4 đã có kết quả tự kiểm. CP5 có bản thiết kế và manifest hợp lệ về tính nhất quán; triển khai Kubernetes và kiểm chứng SLO HTTP thực tế vẫn nằm ngoài các thí nghiệm đã thực hiện.

## 3. Kết quả và bằng chứng

### S1 — Đo và tối ưu một GPU

Phân tích môi trường nằm trong [STACK.md](../../submission/s1/STACK.md); diễn giải từng tag và lý do chọn cấu hình nằm trong [OPTIMISE.md](../../submission/s1/OPTIMISE.md).

| Chỉ số | Baseline | workers0_amp_cl |
|---|---:|---:|
| Train throughput | 728,36 ảnh/s | 780,93 ảnh/s |
| Inference throughput | 1.715,61 ảnh/s | 2.599,19 ảnh/s |
| Inference p95 mỗi batch | 4,682 ms | 6,444 ms |
| Batch inference | 16 | 64 |
| Cold start trong benchmark | 0,191481 s | 0,321164 s |

Các lượt đã lưu gồm `baseline`, `workers2`, `infer64`, `infer_amp`, `infer_amp_cl`, `train_cl`, `train_amp`, `cudnn_tuned`, `best_confirm` và `workers0_amp_cl`. Raw benchmark nằm trong [results/s1](../../results/s1/); các bằng chứng chính là [baseline](../../results/s1/bench_baseline.json), [profile baseline](../../results/s1/profile_baseline_summary.json) và [lượt được chọn](../../results/s1/bench_workers0_amp_cl.json).

Lượt được chọn đạt agreement 100% với bản FP32 cùng weights; `loss_tail_mean` bằng 1,943748 so với 1,846358 của baseline, tỷ lệ 1,052747 và đạt giới hạn 1,15. Agreement là mức khớp dự đoán với bản tham chiếu, không phải accuracy bằng 100% trên nhãn thật.

Cấu hình cuối dùng `NUM_WORKERS = 0`, `BATCH_SIZE = 16`, `INFER_BATCH = 64`; AMP và channels-last áp dụng cho inference, training trở về FP32. Code [pipeline.py](../../lab/s1/pipeline.py) khớp `pipeline_sha: aeb05b9506218b1b` của lượt chọn. [s1.json](../../results/s1.json) dẫn tới `bench_workers0_amp_cl.json` và được dùng làm đầu vào cho S2/S3.

Một thay đổi không giúp ích là tăng workers từ 0 lên 2 ở cấu hình ban đầu: inference giảm từ khoảng 1.716 xuống 1.577 ảnh/s. Các giải thích về chi phí điều phối, bố trí bộ nhớ và mixed precision trong OPTIMISE là giả thuyết khi chưa có profile đủ chi tiết; mỗi cấu hình mới có một lượt đo.

### S2 — Chạy song song, chia dữ liệu và autoscale

[predictions.yaml](../../submission/s2/predictions.yaml) được lưu trong commit `76c99cf` trước matrix; hash file khớp bằng chứng đo. Phân tích đầy đủ nằm trong [FINDINGS.md](../../submission/s2/FINDINGS.md).

| Thí nghiệm | Kết quả chính | Bằng chứng |
|---|---|---|
| Matrix, 8 worker | Đủ 12/12 ô; W1/processes 2,50x, W2/threads 7,77x, W3/async 7,87x | [matrix.json](../../results/s2/matrix.json) |
| Spawn demo | Chạy thành công với start method spawn | [demo_spawn.py](../../lab/s2/demo_spawn.py), commit `7764d24` |
| Scaling W1 | 1 process: 3,733 s; 8 process: 1,229 s; speedup 3,04x | [scale_w1_processes.json](../../results/s2/scale_w1_processes.json) |
| Shard, 4 process | 6.000 kiện xử lý đúng một lần, trùng 0, thiếu 0; imbalance 1,0253x, làm tròn 1,03x | [shard.json](../../results/s2/shard.json) |

Fit Amdahl trên thời gian chuẩn hóa của các điểm 2/4/8 process cho `s ≈ 0,216059`; mức tăng tốc tiệm cận của mô hình khoảng 4,63x. Hệ số này phản ánh phần tuần tự hiệu dụng và overhead của workload hiện tại. Nếu chỉ dùng riêng điểm 8 process thì `s ≈ 0,233`, nên hai cách ước lượng cần được phân biệt.

Matrix lấy chạy tuần tự làm mốc, còn đường scaling lấy pool 1 process làm mốc. Vì vậy, speedup 2,50x trong matrix và 3,04x trong scaling dùng hai baseline khác nhau.

Hai policy được so sánh với cùng seed 1341, cold start 0,321164207 s và cùng 1.853 task được phục vụ:

| Chỉ số | CPU policy | Queue policy |
|---|---:|---:|
| p95 chờ | 150 s | 2 s |
| Vi phạm SLO chờ 2 s của mô phỏng | 93,31% | 0% |
| Worker-seconds | 235 | 455 |
| Late task-seconds | 135.389 | 0 |
| Cost mô phỏng | 27.312,8 | 455 |

Nguồn: [autoscale_cpu_sim.json](../../results/s2/autoscale_cpu_sim.json) và [autoscale_queue_sim.json](../../results/s2/autoscale_queue_sim.json). Cost được tính theo `worker_seconds + 0,2 × late_task_seconds`. Queue policy dùng nhiều worker hơn nhưng giảm cost khoảng 98,33% do loại bỏ phần phạt chờ trễ trong lượt mô phỏng này. [s2.json](../../results/s2.json) đã tổng hợp matrix, scaling, shard và cả hai policy.

### S3 — Thiết kế dịch vụ phân loại ảnh kiện hàng

[DESIGN.md](../../submission/s3/DESIGN.md) trả lời tám câu hỏi theo tám mục; [design.yaml](../../submission/s3/design.yaml) chứa các số để checker đối chiếu.

Kịch bản giả định mở rộng từ 1 lên 100 trạm, mỗi trạm tối đa 1 ảnh/s, tương đương peak 100 RPS. Peak/average bằng 4, tải trung bình 25 RPS và mục tiêu p95 HTTP 200 ms. Công suất API giả định 100 RPS/replica; công suất GPU online giả định bằng 10% throughput S1, tức 259,918536 RPS/replica. Các công suất phục vụ online này cần load test, chưa phải số đo dịch vụ thật.

Với target utilization 70%, sizing cho peak là 2 API replica và 1 GPU replica. Thiết kế giữ một T4 warm, dedicated, có hàng đợi hữu hạn, giới hạn thời gian gom batch, kiểm tra đầu vào và backpressure. API có HPA CPU; tầng GPU cố định một replica, theo dõi hàng đợi để cảnh báo và đánh giá mở rộng. Một GPU không có dự phòng nóng, nên hỏng GPU hoặc cập nhật có thể gây gián đoạn.

Bốn file manifest gồm [model storage](../../submission/s3/manifests/01-model-storage.yaml), [GPU Deployment](../../submission/s3/manifests/02-gpu-deployment.yaml), [API và các Service](../../submission/s3/manifests/03-services-and-api.yaml), [API autoscaler](../../submission/s3/manifests/04-api-autoscaler.yaml). Khi triển khai cần GPU device plugin, storage phù hợp, model repository đã xuất và kiểm chứng, image API và Metrics Server. Readiness của GPU kiểm tra model đã sẵn sàng.

Giá 0,50 USD/GPU-giờ là giả định thiết kế. Một GPU chạy 24 giờ tương ứng 12 USD/ngày; với 2.160.000 request/ngày, chi phí riêng GPU khoảng 0,005556 USD/1.000 request. CPU, RAM, network, storage, monitoring và thuế chưa được tính. Ba nhóm lỗi được phân tích là GPU crash/OOM, hàng đợi quá tải và ảnh đầu vào lỗi; DESIGN còn mô tả API pod hỏng và đánh đổi của phương án tắt GPU ngoài giờ làm việc.

## 4. Quyết định kỹ thuật

- Chọn `workers0_amp_cl` thay vì chỉ lấy lượt có inference throughput cao nhất: throughput 2.599 ảnh/s gần với 2.602 ảnh/s của `infer_amp_cl`, nhưng p95 mỗi batch thấp hơn và train nhanh hơn trong các lượt đã đo. Agreement và loss guard đều đạt.
- Với W1 Python thuần, processes khai thác nhiều lõi; với W2 dùng hashlib và W3 chờ IO, threads có kết quả tốt. Async phù hợp với thời gian chờ IO khi có giới hạn concurrency, giữ thứ tự trả kết quả.
- Shard theo toàn bộ mã kiện bằng SHA-256 để các process thống nhất worker sở hữu kiện và tránh gom tải theo kho; xem commit `2b2a175`.
- Policy queue tính cả worker đang khởi động và có thời gian ổn định trước scale-down; xem commit `6d43b41`. Kết quả trên nhiều seed và cold start 10–40 s hỗ trợ kiểm tra tính tổng quát trong phạm vi mô phỏng.
- S3 giảm mạnh công suất dự trù so với benchmark batch để thể hiện sự chưa chắc chắn khi chuyển sang HTTP online. Mức 10% là giả định cần kiểm chứng, không phải hệ số suy giảm đã đo.

Con số chọn để trình bày khi vấn đáp là cost CPU policy: `235 + 0,2 × 135389 = 27312,8`. Đơn vị là cost mô phỏng; phần phạt tính trên tổng thời gian chờ vượt SLO 2 s. Khi tăng worker để giảm hàng đợi, worker-seconds có thể tăng nhưng phần phạt giảm đủ lớn để tổng cost giảm.

## 5. Khó khăn và cách xử lý

| Dấu hiệu thực tế | Cách xử lý và bằng chứng sau sửa |
|---|---|
| Nhập lệnh Python trực tiếp vào PowerShell gây ParserError | Chạy mã Python trong ô Code của Colab; dùng lệnh PowerShell riêng trên laptop |
| Một số tối ưu S1 làm inference hoặc train chậm hơn | Giữ raw benchmark từng tag, so sánh report và lựa chọn theo số đo; chưa kết luận nguyên nhân khi thiếu profiling |
| Kết quả `best_confirm` thấp hơn lượt trước dù khôi phục cấu hình | Đối chiếu source/fingerprint; thử riêng worker 2 → 0, giữ bằng chứng hai lượt và ghi nhận giới hạn của phép đo đơn |
| Processes lỗi `Can't get local object ... lambda` | Gửi hàm và đối số trực tiếp vào pool spawn; kiểm tra thứ tự kết quả và ngoại lệ trong test |
| Async W3 chưa được triển khai | Dùng semaphore và gather; kiểm tra giới hạn concurrency, thứ tự và truyền ngoại lệ |
| Shard có 4.874 kiện trùng, thiếu 578 kiện, imbalance 3,064x | Dùng khóa toàn mã kiện và SHA-256; sau sửa trùng/thiếu đều 0, imbalance 1,0253x |
| Bài DESIGN ban đầu được điền ở thư mục templates | Chuyển nội dung sang submission, giữ phần viết và đồng bộ YAML/manifest với phương án 1 GPU |

[matrix_initial.json](../../results/s2/matrix_initial.json) và [shard_initial.json](../../results/s2/shard_initial.json) giữ kết quả lỗi ban đầu; các file matrix/shard chính lưu kết quả đo lại sau sửa.

## 6. Tự đánh giá và phạm vi AI hỗ trợ

### Kết quả tự kiểm

| Phần | Điểm script hiện có | Tối đa |
|---|---:|---:|
| S1 | 19 | 25 |
| S2 | 30 | 30 |
| S3 | 12 | 12 |
| Tổng | 61 | 67 |

Nguồn: [score_public.json](../../results/score_public.json). S1 còn thiếu điểm ở mục tiêu speedup inference và training. Các ngưỡng GPU trong repo đang ở trạng thái chưa hiệu chuẩn; điểm script là ước tính thực hành. Phần TA tối đa 33 điểm và vấn đáp chưa được chấm; báo cáo không suy ra điểm chính thức từ kết quả này. Chưa thực hiện bonus.

`s3 check` đạt 19/19. Tổng cộng 24 test đã chạy đạt, gồm 13 test S2 trong [submission/s2](../../submission/s2/) và 11 test hạ tầng trong [tests](../../tests/). Hash các file FROZEN đã được kiểm tra còn nguyên. Những kiểm tra này xác nhận các thuộc tính đã kiểm, không thay thế một lần triển khai và load test dịch vụ thật.

### AI đã hỗ trợ những gì

ChatGPT/Codex được sử dụng để hướng dẫn chạy lệnh, đọc lỗi, gợi ý tối ưu, hỗ trợ sửa code S2, viết test, đối chiếu số liệu, hỗ trợ dự đoán S2 trước phép đo, đề xuất ứng dụng S3, tạo và đồng bộ YAML/manifest, rà soát tài liệu và soạn bản báo cáo tổng hợp này. Một số lệnh kiểm tra và đo lại S2 được Codex thực thi trực tiếp trong workspace trên laptop học viên. S1 được chạy trên Colab theo các thao tác của học viên; bằng chứng được chuyển về repo.

Các kết quả được kiểm chứng bằng benchmark/harness của repo, kiểm tra agreement/loss, test hồi quy, fingerprint thiết bị, hash pipeline, hash file dự đoán và phép tính lại từ JSON gốc. Học viên cần rà soát phần AI hỗ trợ, hiểu rõ code và giải thích được các số trong bài trước khi nộp.

### Giới hạn còn lại

- Mỗi cấu hình S1 mới có một lượt đo; chưa có khoảng tin cậy hoặc phân tích biến động GPU/CPU qua nhiều lần lặp.
- Số đo GPU theo batch và cold start benchmark chưa bao gồm toàn bộ HTTP, scheduling, pull image và readiness của dịch vụ thực tế. SLO S2 là chờ 2 s, khác SLO HTTP 200 ms được đề xuất ở S3.
- Lịch sử commit laptop chưa lưu một commit code riêng cho mọi tag S1 tại thời điểm chạy trên Colab. Raw benchmark có hash của pipeline, nhưng chưa có đầy đủ snapshot source của mọi tag; hạn chế này cần được khai rõ khi đối chiếu bằng chứng.
- Chưa chạy cluster ở chế độ `--live`, triển khai các manifest, build image API hoặc kiểm chứng model repository trên Triton. ResNet-18/CIFAR-10 của lab là mô hình thử nghiệm, chưa được đánh giá trên ảnh kiện hàng thực tế.
- Capacity, thời gian xử lý online, giá GPU và kế hoạch chi phí S3 là giả định thiết kế. Một GPU chưa đáp ứng yêu cầu dự phòng nóng.
- Việc push và tự nộp link LMS cần được kiểm tra riêng sau khi hoàn tất nội dung; trạng thái tự chấm cục bộ chưa xác nhận việc nộp bài.

## 7. Tài liệu tham khảo

- [Đề bài LAB 17](../../README.md), [checkpoints](../../CHECKPOINTS.md), [rubric](../../RUBRIC.md), [quy tắc](../../RULES.md) và [yêu cầu nộp](../../SUBMISSION.md): phạm vi thực hành và bằng chứng cần có.
- [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/) và [NVCC](https://docs.nvidia.com/cuda/cuda-compiler-driver-nvcc/): tương thích driver/runtime và kiến trúc GPU trong STACK.
- [PyTorch Automatic Mixed Precision](https://docs.pytorch.org/docs/stable/amp.html) và [Channels Last](https://docs.pytorch.org/tutorials/intermediate/memory_format_tutorial.html): tham khảo cách thử AMP và memory format.
- [Python 3.12 hashlib](https://docs.python.org/3.12/library/hashlib.html): cơ chế nhả GIL khi hash dữ liệu khối lớn, dùng để giải thích W2.
- [Kubernetes GPU scheduling](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/), [probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/) và [HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/): tham khảo cấu trúc manifest.
- [NVIDIA Triton 25.02](https://docs.nvidia.com/deeplearning/triton-inference-server/release-notes/rel-25-02.html): runtime phục vụ được đề xuất trong manifest S3; chưa có benchmark Triton của bài này.
