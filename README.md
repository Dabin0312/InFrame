# InFrame · 실내 소화기 점검 보조

가천대학교 인공지능학과 P실무프로젝트 AI 2분반 6조

공장 설비동이나 물류센터에서는 담당자가 긴 동선을 반복해서 걸으며 기기별 상태를 기록합니다. InFrame은 사족보행 로봇 **Unitree Go2 EDU**가 등록된 소화기를 찾아 촬영하고, 담당자가 이상이 의심되는 기기와 판독이 어려운 항목을 근거 사진으로 확인할 수 있게 합니다.

[프로젝트 페이지](https://dabin0312.github.io/InFrame/) · [사진 압력 점검 체험](https://dabin0312.github.io/InFrame/#own-data) · [Go2 현장키트](https://github.com/Dabin0312/InFrame/releases/tag/go2-fieldkit-v1) · [시연 영상](inspection/FILM.md)

## 전체 프레임워크

[![등록 위치 확인부터 기기별 판독과 재촬영, 결과 저장까지의 흐름](inspection/study/framework.png)](https://dabin0312.github.io/InFrame/#method)

1. **이동과 식별** — 지도에 등록한 정차 지점으로 이동합니다. 카메라에서 찾은 소화기와 벽면 좌표를 대조해 사진을 기기별로 연결합니다.
2. **압력계** — YOLO로 계기판을 찾습니다. SmolVLM-256M의 SigLIP 시각 인코더에서 추출한 특징으로 합성곱 신경망이 바늘의 중심과 끝, 녹색 띠의 양 끝을 예측합니다. 네 점의 위치와 원본의 색·선을 대조해 압력 표시를 판독합니다.
3. **내용연한** — 한국어 PP-OCRv5로 ‘내용연한’과 연월을 찾아 제조일과 구분합니다.
4. **재촬영과 기록** — 범위 안과 밖 모두 결과가 확정되면 해당 항목의 촬영을 끝냅니다. 근거가 부족한 항목만 다시 보고, 끝까지 읽지 못한 항목은 보류합니다. 기기별 기록에 사진과 후속 확인 사항을 남깁니다.

[Go2 실기기 소스](inspection/go2/) · [학습·평가 코드](inspection/) · [브라우저 판독기](inspection/browser/) · [원자료 출처](DATA-NOTICES.md)

## 배포와 검증

학교 소화기 두 대를 방문하는 경로를 Go2 EDU에 배포했습니다. 아래 학교 사진 결과는 저장한 원본에 촬영 종료 규칙을 적용한 기록입니다. 압력 범위는 사진에 보이는 지침을 기준으로 하며, 용기 내부의 실제 압력은 별도 확인이 필요합니다.

| 검증 환경 | 확인한 내용 | 결과 |
|---|---|---|
| [MuJoCo 두 층 순찰](https://dabin0312.github.io/InFrame/#routes) | 층마다 소화기 두 대 방문 후 출발점 복귀 | 기기 식별 4/4, 복귀 2/2. 이상 알림 1건, 재점검 3건 |
| [MuJoCo 촬영 방식](inspection/study/trials.csv) | 3개 배치 × 2대 × 3가지 가시 조건 | 항상 이동과 보류 시 이동 모두 9/18 정답. 보류 시에만 이동하면 두 번째 정차가 18회에서 14회로, 조건당 평균 시간이 455초에서 366초로 감소 |
| [별도 배치 시험](inspection/study/additional-trials.csv) | 위치당 한 장씩 촬영한 6개 조건 | 세 방식 모두 1/6 정답. 이상 조건 3건 모두 보류 |
| [Habitat-Sim](https://dabin0312.github.io/InFrame/#replay) | 성 내부와 아파트에서 근거리 판독 | 계기가 보일 때 장면별 30/30 정답. 가림 12건 모두 보류, 기기 제거 12회 오보고 0건 |
| [시설 사진](inspection/study/facility-results.json) | 기기별 기준과 압력 판독 일치 여부 | 기존 11/12, 개발용 3/3, 개발 후 처음 평가한 기기 2/2 |
| [학교 사진](https://dabin0312.github.io/InFrame/#school) | 제조번호 두 개, 기기당 원본 4장 | 004152는 첫 장, 004902는 두 번 보류 후 세 번째 장에서 압력 판독. 날짜는 전체 8장 중 7장에서 2031년 12월로 인식 |

## 실행과 재집계

[전체 현장키트](https://github.com/Dabin0312/InFrame/releases/tag/go2-fieldkit-v1)에 실기기 실행 파일과 모델, 설정을 포함했습니다. [실험별 기록](inspection/study/)과 [MuJoCo 소스](inspection/simulation-source.zip)는 별도로 제공합니다. 시뮬레이션 재실행과 학습에는 해당 환경과 외부 데이터가 필요합니다.

저장소 루트에서 Python 표준 라이브러리로 공개 기록을 검증할 수 있습니다. 마지막 명령을 실행한 뒤 브라우저에서 http://localhost:8000 을 열면 프로젝트 페이지가 표시됩니다.

```sh
python3 inspection/verify.py
python3 inspection/check_results.py
python3 -m http.server 8000
```

## 이전 탐색 실험

[OVSegDT ObjectNav](https://dabin0312.github.io/InFrame/objectnav.html) · [Semantic SLAM·H4](https://dabin0312.github.io/InFrame/h4-project.html) · [Go2 모의 연결](https://dabin0312.github.io/InFrame/go2-edu.html) · [단계별 재현 기록](RUNBOOK.md)
