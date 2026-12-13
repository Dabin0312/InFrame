# InFrame 점검 시스템

[실기기 소스와 실행 키트](go2/) · [실험별 검증 자료](study/) · [시연 영상](FILM.md) · [브라우저 판독기](browser/)

## 실행 환경

- **Go2 EDU** — 지도와 기기 대장을 연결해 정차 지점에서 소화기 본체를 확인합니다. v9 압력 판독과 한국어 PP-OCRv5의 내용연한 인식을 독립적으로 기록합니다.
- **시설 사진 평가** — [read_photo.py](read_photo.py)는 원본 해상도의 작은 계기와 바늘 끝을 재검토합니다. 일부 경계 사례에서만 Qwen2-VL의 원본·반전 응답을 대조합니다. [환경 및 체크포인트](environment.json)와 [기기별 결과](study/facility-results.json)를 함께 제공합니다.
- **웹 체험** — ONNX 검출기와 96 × 96 LandmarkNet을 이용한 압력 판독 예제입니다. 사진을 서버로 전송하지 않습니다.

## 사진 판독과 학습

CUDA 환경에서 [v9 실행 자료](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)를 풀고 Qwen2-VL-2B-Instruct 체크포인트 경로를 지정합니다.

```bash
python read_photo.py --release /path/to/v9 --qwen /path/to/Qwen2-VL-2B-Instruct photo.jpg
```

[특징 추출](foundation.py)과 [기준점 학습](fit_final.py)은 고정된 SigLIP 인코더와 네 점을 예측하는 합성곱 신경망을 사용합니다. [비교 평가](final_eval.py), [공개 계기 판독기 어댑터](ogr_adapter.py), [Qwen3 비교](qwen3.py)는 연구용 코드입니다. 학습 및 비교 재실행에는 별도 원본, 모델 가중치와 해당 실험 환경이 필요합니다. 공개 자료에는 타사 기사 사진 원본을 포함하지 않습니다.

## 검증

저장소 루트에서 다음 명령으로 공개 관측 기록을 다시 집계합니다. 기기 제어나 GPU 없이 Python 표준 라이브러리만 사용합니다.

```bash
python3 inspection/verify.py
python3 inspection/check_results.py
```

[MuJoCo 실험 코드](simulation-source.zip) · [층별 실행 기록](study/mujoco-records.zip) · [Habitat-Sim 실행별 기록](episodes.json) · [시뮬레이션 녹화 자료](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)

기존 verify.py의 설치 사진은 앞선 v8·v9 실험입니다. 최종 시설 12대, 개발용 3대, 추가 평가 2대는 check_results.py에서 분리해 확인합니다.
