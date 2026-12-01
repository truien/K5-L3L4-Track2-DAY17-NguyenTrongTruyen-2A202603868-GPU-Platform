# S1 – GPU Software Stack and Compatibility

## 1. Môi trường thực thi (GPU Software Stack)

Môi trường thực nghiệm có chuỗi phần cứng và phần mềm như sau:

```text
NVIDIA Tesla T4 (Compute Capability 7.5)
                ↓
NVIDIA Driver 580.82.07
                ↓
CUDA Runtime 13.0
                ↓
PyTorch 2.14.1+cu130
                ↓
ResNet-18
```

| Thành phần | Phiên bản | Vai trò |
|---|---|---|
| GPU | NVIDIA Tesla T4 | Thực hiện các phép tính song song trên GPU. |
| Compute Capability | 7.5 (sm_75) | Xác định kiến trúc và tập lệnh GPU hỗ trợ. |
| NVIDIA Driver | 580.82.07 | Trung gian giao tiếp giữa phần mềm và phần cứng GPU. |
| CUDA Runtime | 13.0 | Cung cấp môi trường thực thi các phép tính CUDA. |
| PyTorch | 2.14.1+cu130 | Framework deep learning được xây dựng với CUDA 13.0. |
| Model | ResNet-18 | Mạng neural convolutional được sử dụng để phân loại hình ảnh. |

Khi ResNet-18 thực hiện inference, PyTorch điều phối các phép toán tensor thông qua CUDA. CUDA sử dụng NVIDIA Driver để thực thi các kernel trên Tesla T4.

Các thành phần trong chuỗi này phải tương thích với nhau để chương trình có thể sử dụng GPU chính xác.

## 2. Điều gì xảy ra nếu PyTorch yêu cầu CUDA mới hơn mức driver hỗ trợ?

NVIDIA Driver chịu trách nhiệm cung cấp các chức năng cần thiết để CUDA giao tiếp với GPU.

Nếu phiên bản CUDA mà PyTorch yêu cầu vượt quá khả năng tương thích của driver hiện tại, quá trình khởi tạo CUDA hoặc thực thi kernel có thể thất bại.

Một số biểu hiện có thể xảy ra:

- `torch.cuda.is_available()` trả về `False`.
- Không thể chuyển tensor hoặc model sang GPU.
- Chương trình báo lỗi khi khởi tạo CUDA hoặc thực hiện inference.

Ví dụ thông báo lỗi:

```text
CUDA driver version is insufficient for CUDA runtime version
```

Các phương án khắc phục:

- Nâng cấp NVIDIA Driver lên phiên bản tương thích.
- Cài đặt phiên bản PyTorch được xây dựng với CUDA phù hợp với driver hiện tại.
- Sử dụng cơ chế CUDA Compatibility nếu cấu hình được NVIDIA hỗ trợ.

Không phải mọi trường hợp CUDA mới hơn driver đều thất bại, vì NVIDIA có cơ chế Minor Version Compatibility và Forward Compatibility trong những điều kiện nhất định.

## 3. Vì sao chương trình chỉ biên dịch cho sm_90 không phù hợp với Tesla T4?

Compute Capability là thông số xác định kiến trúc, tập lệnh và những tính năng tính toán mà GPU NVIDIA hỗ trợ.

| Thông số | Tesla T4 | GPU kiến trúc Hopper, ví dụ H100 |
|---|---|---|
| Architecture | Turing | Hopper |
| Compute Capability | 7.5 | 9.0 |
| Compilation target | sm_75 | sm_90 |

Nếu chương trình chỉ chứa mã máy CUDA được biên dịch cho `sm_90`, Tesla T4 không thể thực thi mã đó vì GPU này sử dụng kiến trúc `sm_75`.

Mã máy GPU không được đảm bảo tương thích giữa các thế hệ kiến trúc có major compute capability khác nhau.

Chương trình có thể báo lỗi:

```text
CUDA error: no kernel image is available for execution on the device
```

Để khắc phục, cần biên dịch chương trình với kiến trúc phù hợp với Tesla T4:

```bash
nvcc -arch=sm_75 kernel.cu -o kernel
```

Đối với quá trình build CUDA extension trong PyTorch, có thể thiết lập:

```bash
export TORCH_CUDA_ARCH_LIST="7.5"
```

Nếu muốn hỗ trợ cả Tesla T4 và GPU Hopper:

```bash
export TORCH_CUDA_ARCH_LIST="7.5;9.0"
```

Nâng cấp driver hoặc CUDA Runtime không thể biến Tesla T4 từ compute capability 7.5 thành 9.0, vì compute capability là đặc tính của phần cứng.

## Kết luận

Để ứng dụng AI có thể thực thi trên GPU, cần đảm bảo hai điều kiện tương thích độc lập:

1. **Software compatibility:** NVIDIA Driver tương thích với CUDA Runtime mà PyTorch sử dụng.
2. **Hardware compatibility:** CUDA kernel được biên dịch cho kiến trúc mà GPU hỗ trợ.

Với môi trường Tesla T4, chương trình cần hỗ trợ compute capability 7.5 (`sm_75`), đồng thời sử dụng phiên bản NVIDIA Driver, CUDA và PyTorch tương thích.

## Tài liệu tham khảo

- NVIDIA CUDA Compatibility: https://docs.nvidia.com/deploy/cuda-compatibility/
- NVIDIA CUDA Compiler Driver: https://docs.nvidia.com/cuda/cuda-compiler-driver-nvcc/
