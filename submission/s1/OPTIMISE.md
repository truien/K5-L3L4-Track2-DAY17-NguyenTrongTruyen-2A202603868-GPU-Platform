# S1 – GPU Performance Optimisation

## 1. Baseline – Đánh giá hiệu năng ban đầu

### 1.1. Môi trường thực nghiệm

- GPU: NVIDIA Tesla T4.
- Compute Capability: 7.5.
- NVIDIA Driver: 580.82.07.
- CUDA Runtime: 13.0.
- PyTorch: 2.14.1+cu130.
- Model: ResNet-18.

### 1.2. Kết quả baseline

| Metric | Giá trị |
|---|---:|
| Training throughput | 728 img/s |
| Inference throughput | 1.716 img/s |
| Inference P95 latency | 4,68 ms |
| Cold start | 0,2 s |
| Data waiting time | 9,24 ms |
| Data transfer + computation | 23,82 ms |

Tổng thời gian của hai thành phần được profile:

\[
T = 9,24 + 23,82 = 33,06\text{ ms}
\]

Tỷ lệ thời gian chờ dữ liệu:

\[
\frac{9,24}{33,06}\times100\%=27,95\%
\]

Tỷ lệ thời gian truyền dữ liệu và tính toán:

\[
\frac{23,82}{33,06}\times100\%=72,05\%
\]

Kết quả profile cho thấy khoảng 28% thời gian nằm ở quá trình chờ dữ liệu, trong khi khoảng 72% nằm ở quá trình truyền dữ liệu và tính toán.

Từ đó, thực nghiệm tập trung vào hai nhóm tối ưu:

- Tối ưu data pipeline nhằm giảm thời gian chờ và chi phí điều phối DataLoader.
- Tối ưu GPU computation thông qua batch size, Automatic Mixed Precision (AMP), channels-last memory format và cuDNN.

Profile hiện tại chưa tách riêng thời gian truyền dữ liệu và thời gian tính toán GPU. Vì vậy, chưa thể khẳng định GPU computation là nút thắt duy nhất.

## 2. Các thực nghiệm tối ưu

### 2.1. Bảng tổng hợp kết quả

| Experiment | Train img/s | Infer img/s | Infer speedup | P95 (ms) | Cold start (s) |
|---|---:|---:|---:|---:|---:|
| baseline | 728 | 1.716 | 1,00x | 4,68 | 0,2 |
| best_confirm | 713 | 1.556 | 0,91x | 24,03 | 0,5 |
| cudnn_tuned | 688 | 1.452 | 0,85x | 21,52 | 0,5 |
| infer64 | 743 | 2.483 | 1,45x | 17,60 | 0,4 |
| infer_amp | 717 | 1.459 | 0,85x | 25,56 | 0,5 |
| infer_amp_cl | 746 | 2.602 | 1,52x | 16,18 | 0,5 |
| train_amp | 700 | 2.420 | 1,41x | 21,36 | 0,4 |
| train_cl | 576 | 2.462 | 1,44x | 17,30 | 0,5 |
| workers0_amp_cl | 781 | 2.599 | 1,52x | 6,44 | 0,3 |
| workers2 | 735 | 1.577 | 0,92x | 10,63 | 0,3 |

Speedup được tính theo công thức:

\[
Speedup=\frac{Throughput_{experiment}}{Throughput_{baseline}}
\]

Các phép so sánh dưới đây sử dụng baseline hoặc cấu hình liên quan làm mốc tham chiếu. Do chưa có đầy đủ command line và cấu hình của từng lượt chạy, không mặc định rằng mọi khác biệt hiệu năng đều xuất phát từ một tham số duy nhất.

### 2.2. workers2 – Tăng DataLoader workers

**Nút thắt cần xử lý:** Thời gian chờ dữ liệu chiếm khoảng 27,95% thời gian được profile.

**Thay đổi:** Thử sử dụng 2 DataLoader workers để xử lý dữ liệu song song.

**Kết quả:**

- Training: 728 → 735 img/s, tăng 0,96%.
- Inference: 1.716 → 1.577 img/s, giảm 8,10%.
- P95: 4,68 → 10,63 ms.
- Cold start: 0,2 → 0,3 s.

**Đánh giá:**

Thay đổi không mang lại lợi ích đáng kể cho training và làm giảm hiệu năng inference.

Một giả thuyết là chi phí tạo worker, truyền dữ liệu giữa các process, đồng bộ và điều phối DataLoader lớn hơn lợi ích của việc tải dữ liệu song song trong workload này.

Do chưa có profile riêng cho từng worker, nguyên nhân trên chưa được xác nhận.

### 2.3. train_amp – Automatic Mixed Precision cho training

**Nút thắt cần xử lý:** Chi phí tính toán và sử dụng bộ nhớ GPU trong training.

**Thay đổi:** Thử sử dụng Automatic Mixed Precision (AMP) trong training.

AMP cho phép sử dụng độ chính xác thấp hơn đối với những phép toán phù hợp, đồng thời giữ độ chính xác cao hơn cho các phép toán cần thiết.

**Kết quả:**

- Training: 728 → 700 img/s, giảm 3,85%.
- Inference: 1.716 → 2.420 img/s, tăng 41,03%.
- P95 inference: 4,68 → 21,36 ms.

**Đánh giá:**

AMP trong cấu hình này không cải thiện training throughput.

Một giả thuyết là workload ResNet-18 chưa đủ lớn để bù đắp chi phí chuyển đổi kiểu dữ liệu và các thao tác bổ sung liên quan đến mixed precision.

Inference throughput tăng, nhưng chưa thể quy trực tiếp mức tăng này cho training AMP vì chưa xác nhận các tham số inference khác có được giữ nguyên hay không.

### 2.4. train_cl – Channels-last cho training

**Nút thắt cần xử lý:** Hiệu quả truy cập bộ nhớ và thực thi các phép convolution.

**Thay đổi:** Thử sử dụng channels-last memory format trong training.

Channels-last thay đổi cách tensor được bố trí trong bộ nhớ nhằm tạo điều kiện cho các kernel convolution phù hợp hoạt động hiệu quả hơn.

**Kết quả:**

- Training: 728 → 576 img/s, giảm 20,88%.
- Inference: 1.716 → 2.462 img/s, tăng 43,47%.
- P95 inference: 17,30 ms.

**Đánh giá:**

Đây là cấu hình có training throughput thấp nhất trong các lượt thử nghiệm.

Một giả thuyết là chi phí chuyển đổi memory format hoặc việc một số toán tử không tận dụng hiệu quả channels-last đã làm giảm lợi ích của tối ưu này.

Cần kiểm tra operator-level profiling để xác nhận nguyên nhân.

### 2.5. infer64 – Tăng inference batch size

**Nút thắt cần xử lý:** Khả năng khai thác tài nguyên tính toán song song của GPU.

**Thay đổi:** Sử dụng inference batch size bằng 64.

Batch size lớn hơn cho phép GPU xử lý nhiều ảnh trong một lần thực thi, có thể giúp giảm chi phí điều phối tính trên mỗi ảnh.

**Kết quả:**

- Training: 743 img/s.
- Inference: 1.716 → 2.483 img/s, tăng 44,70%.
- P95: 4,68 → 17,60 ms.
- Cold start: 0,2 → 0,4 s.

**Đánh giá:**

Batch 64 cải thiện đáng kể inference throughput.

Tuy nhiên, P95 latency cũng tăng. Điều này cho thấy sự đánh đổi giữa throughput và latency trong cấu hình benchmark.

Batch size lớn phù hợp với xử lý số lượng ảnh lớn, nhưng cần đánh giá thêm thời gian chờ gom batch khi triển khai dịch vụ online.

### 2.6. infer_amp – Automatic Mixed Precision cho inference

**Nút thắt cần xử lý:** Chi phí tính toán và truy cập bộ nhớ trong inference.

**Thay đổi:** Thử sử dụng AMP trong inference để tận dụng khả năng tính toán mixed precision của GPU Tesla T4.

**Kết quả:**

- Training: 717 img/s.
- Inference: 1.716 → 1.459 img/s, giảm 14,98%.
- P95: 4,68 → 25,56 ms.
- Cold start: 0,2 → 0,5 s.

**Đánh giá:**

AMP trong cấu hình thử nghiệm này không cải thiện inference throughput. Đồng thời, đây là lượt có P95 latency cao nhất trong bảng kết quả.

Một số giả thuyết giải thích kết quả:

- Chi phí chuyển đổi giữa các kiểu dữ liệu.
- Kích thước workload chưa đủ để tận dụng Tensor Cores hiệu quả.
- Các kernel hoặc memory format chưa phù hợp với mixed precision.
- Chi phí điều phối lớn hơn phần thời gian tính toán tiết kiệm được.

Các giả thuyết này cần được kiểm chứng bằng GPU profiling. Kết quả không chứng minh rằng AMP luôn làm giảm hiệu năng, mà chỉ cho thấy cấu hình AMP đang thử nghiệm chưa mang lại lợi ích.

### 2.7. infer_amp_cl – Kết hợp AMP và channels-last

**Nút thắt cần xử lý:** Hiệu quả tính toán và bố trí dữ liệu trong bộ nhớ GPU.

**Thay đổi:** Kết hợp AMP với channels-last memory format trong inference.

**Kết quả:**

- Training: 746 img/s.
- Inference: 1.459 → 2.602 img/s so với infer_amp, tăng 78,34%.
- Inference tăng 51,63% so với baseline.
- P95: 25,56 → 16,18 ms so với infer_amp.
- Cold start: 0,5 s.

**Đánh giá:**

Đây là cấu hình đạt inference throughput cao nhất trong các lượt thử nghiệm.

Một giả thuyết là channels-last giúp các phép convolution sử dụng kernel phù hợp hơn với mixed precision và Tensor Cores.

Tuy nhiên, cần xác nhận các tham số khác giữa hai lượt chạy trước khi kết luận mức cải thiện hoàn toàn đến từ channels-last.

P95 latency vẫn cao hơn baseline, do đó cần tiếp tục tối ưu nếu ứng dụng yêu cầu phản hồi nhanh.

### 2.8. cudnn_tuned – Tối ưu cuDNN

**Nút thắt cần xử lý:** Hiệu quả thực thi các kernel convolution của ResNet-18.

**Thay đổi:** Thử nghiệm cấu hình tinh chỉnh cuDNN để cải thiện việc thực thi các phép toán deep learning.

**Kết quả:**

- Training: 728 → 688 img/s, giảm 5,49%.
- Inference: 1.716 → 1.452 img/s, giảm 15,38%.
- P95: 21,52 ms.
- Cold start: 0,5 s.

**Đánh giá:**

Cấu hình cuDNN được thử nghiệm không cải thiện throughput.

Một giả thuyết là thuật toán được lựa chọn không phù hợp với workload hoặc chi phí lựa chọn kernel và khởi tạo ảnh hưởng đến kết quả đo.

Chưa có đủ bằng chứng để xác định nguyên nhân chính xác. Cần kiểm tra thiết lập cuDNN, thời gian warm-up và profile từng kernel.

### 2.9. best_confirm – Kiểm tra lại cấu hình tối ưu

**Nút thắt cần xử lý:** Tính ổn định và khả năng tái lập kết quả benchmark.

**Thay đổi:** Thực hiện lượt kiểm tra lại cấu hình được xem xét là cấu hình tốt.

**Kết quả:**

- Training: 713 img/s.
- Inference: 1.556 img/s, thấp hơn baseline 9,32%.
- P95: 24,03 ms.
- Cold start: 0,5 s.

**Đánh giá:**

Lượt xác nhận không đạt hiệu năng tốt hơn baseline.

Kết quả cho thấy không nên lựa chọn cấu hình chỉ dựa trên tên gọi hoặc một phép đo có throughput cao.

Các nguyên nhân có thể liên quan đến khác biệt cấu hình, điều kiện thực nghiệm, warm-up hoặc biến động tài nguyên hệ thống. Chưa thể xác định nguyên nhân vì chưa có đầy đủ cấu hình và nhiều lần đo lặp lại.

### 2.10. workers0_amp_cl – Kết hợp AMP, channels-last và không sử dụng DataLoader worker phụ

**Nút thắt cần xử lý:**

- Chi phí điều phối DataLoader.
- Hiệu quả tính toán mixed precision.
- Hiệu quả bố trí dữ liệu trong bộ nhớ.
- P95 latency của cấu hình inference throughput cao.

**Thay đổi:** Thử cấu hình kết hợp AMP, channels-last và `num_workers=0`, với inference batch size bằng 64.

Trong cấu hình cuối, AMP và channels-last chỉ áp dụng cho inference qua `prepare_for_inference` và `infer_step`. Training đã được khôi phục về FP32, không dùng AMP hoặc channels-last trong `train_one_epoch`.

**Kết quả so với baseline:**

- Training: 728 → 781 img/s, tăng 7,28%.
- Inference: 1.716 → 2.599 img/s, tăng 51,46%.
- P95: 4,68 → 6,44 ms.
- Cold start: 0,2 → khoảng 0,3 s.

**Kết quả so với infer_amp_cl:**

- Training: 746 → 781 img/s, tăng 4,69%.
- Inference: 2.602 → 2.599 img/s, giảm khoảng 0,12%.
- P95: 16,18 → 6,44 ms, giảm 60,20%.
- Cold start: 0,5 → khoảng 0,3 s.

**Đánh giá:**

Cấu hình này đạt training throughput cao nhất, đồng thời duy trì inference throughput gần như tương đương cấu hình nhanh nhất.

P95 latency giảm đáng kể so với infer_amp_cl, trong khi throughput chỉ giảm khoảng 0,12%.

Một giả thuyết là việc sử dụng `num_workers=0` giúp giảm chi phí điều phối và truyền dữ liệu giữa các process đối với workload benchmark hiện tại.

**So sánh trực tiếp với best_confirm:**

Đối chiếu hai bản `pipeline.py` lưu từ Colab cho thấy mã nguồn chỉ thay đổi `NUM_WORKERS` từ 2 sang 0; inference vẫn dùng batch 64, AMP và channels-last, còn training vẫn FP32.

| Metric | best_confirm | workers0_amp_cl |
|---|---:|---:|
| NUM_WORKERS | 2 | 0 |
| Training throughput (img/s) | 713 | 781 |
| Inference throughput (img/s) | 1.556 | 2.599 |
| P95 mỗi batch inference (ms) | 24,034 | 6,444 |
| Cold start (s) | 0,465436 | 0,321164 |

Nguồn: [bench_best_confirm.json](../../results/s1/bench_best_confirm.json) và [bench_workers0_amp_cl.json](../../results/s1/bench_workers0_amp_cl.json). Hai lượt có `pipeline_sha` lần lượt là `a0691ebe28a57dd6` và `aeb05b9506218b1b`, cùng GPU và phiên bản thư viện theo fingerprint.

Cặp này phù hợp hơn để đánh giá riêng thay đổi worker so với so sánh với baseline. Tuy nhiên, mỗi cấu hình mới có một lượt đo, nên cần lặp lại để đánh giá sai số và chưa thể khẳng định mức cải thiện luôn ổn định hoặc xác định chính xác chi phí nào đã giảm.

**Kiểm tra agreement và loss của lượt được chọn:**

| Kiểm tra | Giá trị | Kết quả |
|---|---:|---|
| Agreement với bản FP32 cùng weights | 1,000 = 100% | Đạt ngưỡng tối thiểu 98% |
| Loss cuối epoch của baseline (`loss_tail_mean`) | 1,8463582963943481 | Mốc tham chiếu |
| Loss cuối epoch của workers0_amp_cl | 1,9437480964660645 | Dùng để kiểm tra loss guard |
| Tỷ lệ loss so với baseline | 1,052746966968385 | Đạt giới hạn ≤ 1,15 |

Loss tăng khoảng 5,27% so với baseline, vẫn nằm trong giới hạn cho phép 15%. Đây là trung bình loss của 20% bước cuối epoch theo benchmark, không phải loss của riêng bước cuối. Agreement đo mức khớp dự đoán với bản FP32 dùng cùng weights; nó không phải accuracy phân loại trên nhãn thật và không chứng minh accuracy bằng 100%.

## 3. Lựa chọn cấu hình cuối cùng và export kết quả

### 3.1. So sánh các cấu hình ứng viên

| Metric | baseline | infer_amp_cl | workers0_amp_cl |
|---|---:|---:|---:|
| Training throughput (img/s) | 728 | 746 | 781 |
| Inference throughput (img/s) | 1.716 | 2.602 | 2.599 |
| Inference speedup | 1,00x | 1,52x | 1,52x |
| P95 latency (ms) | 4,68 | 16,18 | 6,44 |
| Cold start (s) | 0,2 | 0,5 | 0,3 |

Mặc dù infer_amp_cl đạt inference throughput cao nhất, workers0_amp_cl được lựa chọn vì mang lại sự cân bằng tốt hơn giữa throughput, latency, training performance và cold start.

Cụ thể:

- Training throughput cao nhất trong toàn bộ thực nghiệm.
- Inference throughput chỉ thấp hơn cấu hình nhanh nhất khoảng 0,12%.
- P95 latency thấp hơn infer_amp_cl khoảng 60,20%.
- Cold start thấp hơn infer_amp_cl theo số liệu đã làm tròn.
- Inference throughput tăng khoảng 51,46% so với baseline.

Baseline vẫn có P95 latency thấp hơn, nhưng throughput thấp hơn đáng kể. Vì mục tiêu tối ưu ưu tiên throughput cao trong khi kiểm soát latency, workers0_amp_cl là phương án cân bằng phù hợp nhất trong các cấu hình đã thử nghiệm.

### 3.2. Kết quả được export

Cấu hình workers0_amp_cl được chọn để export sang `results/s1.json`.

Nguồn benchmark:

`bench_workers0_amp_cl.json`

Các giá trị được export:

| Field | Value |
|---|---|
| source | bench_workers0_amp_cl.json |
| gpu | Tesla T4 |
| valid | true |
| batch | 64 |
| X_gpu_img_s | 2599.18536176425 |
| p50_ms | 3.625079500125139 |
| p95_ms | 6.443878100208167 |
| T_cold_s | 0.321164207000038 |

Các giá trị này được sử dụng làm evidence cho những phần tiếp theo:

- S2: Sử dụng cold start để mô phỏng chính sách autoscaling.
- S3: Sử dụng GPU throughput và cold start làm cơ sở thiết kế capacity planning.

Throughput từ S1 là throughput trong điều kiện benchmark, không phải throughput end-to-end của một dịch vụ inference thực tế.

## 4. Kết luận

Quá trình thực nghiệm cho thấy việc tối ưu GPU không đơn giản là bật tất cả các tính năng tăng tốc.

Một số thay đổi như tăng DataLoader workers, sử dụng AMP riêng lẻ hoặc channels-last trong training không mang lại kết quả tốt trong cấu hình được thử nghiệm.

Ngược lại, batch size 64 và cấu hình kết hợp AMP với channels-last cho thấy khả năng cải thiện inference throughput đáng kể.

Cấu hình cuối cùng workers0_amp_cl đạt:

- Training throughput: 781 img/s.
- Inference throughput: 2.599,19 img/s.
- Inference speedup: khoảng 1,52x.
- P95 latency: 6,44 ms.
- Cold start: 0,321 s.

Kết quả này chứng minh lợi ích của việc lựa chọn cấu hình dựa trên số liệu thực nghiệm thay vì giả định rằng mọi kỹ thuật tối ưu đều cải thiện hiệu năng.

Lượt được chọn đã đạt agreement và loss guard của benchmark. Để tăng độ tin cậy của kết luận, các thực nghiệm tiếp theo cần được lặp lại nhiều lần, kiểm soát biến số, ghi nhận cấu hình đầy đủ, đánh giá sai số và đo thêm accuracy trên nhãn thật nếu đánh giá chất lượng model ngoài phạm vi agreement guard.
