# Warehouse Package Image Classification — S3

## 1. Ứng dụng và tải
Nhân viên tại 100 trạm kho gửi ảnh kiện hàng qua HTTP để nhận nhãn phân loại từ model AI. Mỗi request chứa một ảnh. Giả định mỗi trạm gửi tối đa 1 ảnh/s, tổng peak = 100 RPS. Peak/average = 4 nên tải trung bình = 25 RPS; giả định hoạt động 24 giờ/ngày, tương đương 2.160.000 request/ngày. SLO đề xuất: ít nhất 95% request hợp lệ nhận kết quả trong 200 ms; theo dõi tỷ lệ lỗi riêng, không coi request bị từ chối là thành công. Đây là kịch bản thiết kế, không phải số liệu tải thực tế.
## 2. Nút thắt nằm ở đâu, và bạn biết bằng cách nào
S1 đo trên Tesla T4: throughput 2599.18536176425 ảnh/s, batch 64, P50 3.625 ms, P95 6.444 ms, cold start 0.321164207000038 s, valid=true. Phạm vi latency và cold start chưa được xác nhận là end-to-end. Không lấy throughput batch 64 làm cam kết online: với 100 ảnh/s đến đều, chờ đủ batch 64 mất khoảng 630 ms, vượt SLO.

S2 cho thấy processes nhanh nhất ở W1 (1.294 s so với sequential 3.230 s), threads nhanh nhất ở W2 (0.296 s) và W3 (0.832 s). Mô phỏng queue-based scaling có P95 wait 2 s so với 150 s của CPU-based, giảm 75 lần; tỷ lệ vi phạm SLO mô phỏng lần lượt 0% và 93.31%. Đây là bằng chứng chọn tín hiệu queue, không chứng minh SLO 200 ms của ứng dụng này.

Nút thắt dự kiến là API/preprocessing và thời gian chờ gom batch: công suất API giả định 100 RPS/replica thấp hơn công suất GPU online giả định 259.92 RPS/replica. Chưa xác định được bottleneck thực tế. Cần load test với ảnh đại diện ở 25, 100 và trên 100 RPS; đo HTTP p95, CPU, thời gian decode, queue wait, GPU utilization, VRAM, throughput và lỗi. Đo từng tier độc lập rồi end-to-end. Không suy ra throughput API từ W1–W3.
## 3. Sizing
Công thức R = ceil(peak_rps × load_share / (per_replica_rps × target_util)); Little's Law L = peak_rps × load_share × latency_s, trong điều kiện ổn định, dùng latency trung bình (không dùng P95).
| Tier | X (RPS/replica) | Load share | Target util | Peak replica | Min replica | W trung bình | L |
|---|---:|---:|---:|---:|---:|---:|---:|
| API | 100 | 1 | 0.7 | 2 | 1 | 0.020 s | 2 |
| GPU inference | 259.918536176425 | 1 | 0.7 | 1 | 1 | 0.050 s | 5 |
API: ceil(100/70)=2. GPU: ceil(100/181.9429753234975)=1. GPU X là giả định bảo thủ bằng 10% throughput S1, không phải phép đo online; cần xác minh đạt ít nhất 142.86 RPS để một GPU đáp ứng target utilization 70%. API X, W của cả hai tier và API cold start 1 s đều là giả định. GPU cold start lấy từ S1, không bao gồm đầy đủ scheduling, pull image và readiness. Tổng mean dự kiến của hai tier là 70 ms; không suy ra P95 bằng cách cộng mean. Khi tải trung bình 25 RPS, một API và một GPU đủ theo mô hình. API có thể scale theo CPU từ 1 lên 2; GPU giữ 1 replica trong kịch bản này, theo dõi queue để cảnh báo hoặc mở rộng sau khi đo lại và nâng giới hạn tài nguyên. Không có dự phòng GPU nóng.
## 4. Kiến trúc (vẽ đi)
```mermaid
flowchart TD
    C[100 tram chup anh] --> LB[Ingress / Load Balancer]
    LB --> S[API Service]
    S --> A1[API Pod 1]
    S --> A2[API Pod 2 - peak]
    A1 --> G[GPU Inference Service]
    A2 --> G
    G --> Q[Bounded in-process queue / dynamic batching]
    Q --> M[Model - 1 Tesla T4]
    M -. response .-> G
    Q -. queue depth / oldest age .-> O[Monitoring / scaling signal]
    O -. capacity review .-> G
```

API stateless xác thực, giới hạn kích thước ảnh, kiểm tra ảnh, chuyển request tới GPU service và trả kết quả trên kết nối HTTP ban đầu. Queue nằm trong inference pod, không phải broker độc lập. Dynamic batching đề xuất max batch 64, max wait 10 ms (giả định cần tuning); không đợi đủ batch. Giới hạn queue và deadline, backpressure khi quá tải. API scale theo CPU; GPU queue depth và tuổi request là tín hiệu giám sát, không cam kết autoscale tức thì. Đặt timeout và readiness để tránh gửi request đến pod chưa tải xong model.
## 5. GPU: loại nào, bao nhiêu, chia sẻ thế nào
Một Tesla T4 dedicated cho mỗi inference replica, tổng 1 GPU ở tải trung bình và peak. Chọn cùng loại GPU đã đo S1, tránh ngoại suy sang GPU khác. Không sử dụng time-slicing, MPS hoặc MIG trong thiết kế cơ sở. Đo VRAM peak theo batch, độ ổn định và latency trước triển khai. Giữ một GPU warm để tránh cold start; khi GPU hỏng sẽ gián đoạn cho đến khi phục hồi. Muốn HA cần GPU dự phòng và thay đổi sizing/chi phí.
## 6. Manifest (đặt trong manifests/)
Manifest mẫu đi kèm: hai Deployment, hai Service và HPA API. GPU Deployment yêu cầu nvidia.com/gpu: 1; cluster phải có NVIDIA device plugin và GPU node phù hợp. Image, port, health endpoints và CPU/RAM requests là placeholder hoặc giả định cần khớp với ứng dụng thật. HPA CPU 70% là ngưỡng vận hành đề xuất, không đồng nhất với target utilization throughput. Queue-depth scaling cần exporter và adapter/controller; chưa cấu hình autoscale GPU vì min=peak=1. Ingress/TLS phụ thuộc cluster, chưa cung cấp cấu hình riêng. Manifest chưa được apply hay load test.
## 7. Khi nó hỏng
| Lỗi | Phát hiện | Xử lý |
|---|---|---|
| GPU crash/OOM | readiness, restart count, inference errors | loại endpoint lỗi, restart, retry giới hạn nếu còn deadline; trả 503 nếu không phục hồi kịp |
| Queue quá tải | queue depth, tuổi request, HTTP p95 | queue hữu hạn, 429 khi đầy, cảnh báo và đánh giá tăng capacity |
| Ảnh lỗi/quá lớn | decode error, payload size, dimensions | trả 400/413 trước inference |
| API pod hỏng | readiness, HTTP 5xx | chuyển sang pod khỏe, restart, hạn chế tải trong lúc phục hồi |
Retry có exponential backoff và jitter, không retry 400/413; dùng request ID để truy vết. Queue in-memory có thể mất khi GPU pod hỏng, client phải gửi lại nếu còn deadline. Không tuyên bố exactly-once hoặc zero downtime. S2 sharding 6000/6000 không trùng/bỏ sót chỉ áp dụng cho benchmark.
## 8. Chi phí và một phương án rẻ hơn
Giả định giá GPU 0.50 USD/GPU-hour, không phải báo giá nhà cung cấp. Với 1 GPU chạy 24/7: min = peak = 24 GPU-hour/ngày; 12 USD/ngày, 360 USD/30 ngày. Tải trung bình 25 RPS × 86400 = 2.160.000 request/ngày. Chi phí GPU/1000 request = 12 / 2160000 × 1000 = 0.005555555555555556 USD. Chưa tính CPU, RAM, network, storage, monitoring hay thuế; giả định mọi request được phục vụ.

Phương án rẻ hơn: nếu kho chỉ hoạt động 12 giờ/ngày, schedule GPU bật trước ca và tắt ngoài ca; lý tưởng 12 GPU-hour/ngày, 6 USD/ngày, 180 USD/30 ngày (chưa tính warm-up). Nếu giữ nguyên 25 RPS trong giờ hoạt động thì số request giảm một nửa và chi phí GPU/1000 request không đổi. Không áp dụng nếu phải phục vụ 24/7. Cần kiểm chứng startup thực và lịch vận hành trước lựa chọn.
