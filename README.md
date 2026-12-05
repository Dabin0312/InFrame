# InFrame

**Go2 EDU를 위한 소화기 순찰·압력 점검 시스템.** 순찰 중 발견한 소화기에 ID를 붙이고, 바늘과 녹색 표시 띠가 함께 보이는 위치에서 계기를 다시 촬영합니다. 서로 다른 두 시점의 판독이 일치하면 정상은 기록하고, 압력 이상은 위치와 근거 사진을 담은 현장 점검 요청으로 남깁니다.

[프로젝트 페이지](https://dabin0312.github.io/InFrame/) · [25초 요약 영상](https://dabin0312.github.io/InFrame/inspection/inspection-review.mp4) · [판독기 및 전체 주행 녹화](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)

[![Castle E02 점검의 마지막 카메라 사진](inspection/castle-installed-last.jpg)](https://dabin0312.github.io/InFrame/#replay)

## 점검 방식

1. 전방 RGB-D, 카메라 보정값, 지도 기준 자세로 여러 프레임의 소화기 관측을 같은 기기에 연결합니다.
2. 계기판을 검출하고 바늘 방향과 제조사가 표시한 작동 범위를 비교합니다. v9는 v8의 보류 사례에서 금속 바늘과 유색 눈금의 대비를 추가로 확인합니다.
3. 계기가 작거나 검출 위치가 벗어나면 접근해 밸브를 중앙에 놓습니다. 바늘과 띠 경계가 불명확하면 측면 시점을 요청합니다. 두 시점의 결과로 범위 안·범위 밖·재확인을 기록합니다.

[판독 및 다음 시점 선택](inspection/pigment_inspection.py) · [금속 바늘 측정](inspection/silver_sector.py) · [실사진 출처와 판독 기록](inspection/photos.json)

## 실기 전 검증

| 항목 | 기존 v8 | 개선 v9 |
|---|---:|---:|
| 심 · 첫 사진에서 올바른 압력 판정 | 4/60 | 4/60 |
| 심 · 이동해 재촬영한 뒤 올바른 판정 | 60/60 | 60/60 |
| 심 · 가린 계기의 상태를 보고 | 0/12 | 0/12 |
| 새 현장 실사진 · 압력 이상 검출 | 4/5 | 4/5 |
| 새 현장 실사진 · 범위 밖을 정상으로 판독 | 0/5 | 0/5 |
| 새 정상 참조 사진 · 이상 알림 | 0/1 | 0/1 |

Castle·Apartment에서 배치, 출발 자세, 기기 상태, 이동 예산을 맞췄습니다. 48회 순찰에서 가시 기기 판독 기회가 60건이었습니다. 미사용 사진은 이상 기기 5대와 정상 참조 기기 1대입니다. 보류도 이상 검출률의 분모에 포함했습니다. 현장에서는 학교 Go2 EDU가 스스로 재촬영한 뒤의 기기별 판독률을 측정할 예정입니다. [조건별 실행 기록](inspection/episodes.json) · [현장 판독과 회귀 결과](https://dabin0312.github.io/InFrame/#results)

## 실행

Python 3로 저장된 기록을 재집계하고 프로젝트 페이지를 로컬에서 열 수 있습니다.

```sh
python3 inspection/verify.py
python3 -m http.server 8000
```

브라우저에서 [localhost:8000](http://localhost:8000/)을 열고 장면을 선택하면 주행 영상, 전후 경로, 첫 사진과 마지막 사진이 연결됩니다. 공개 페이지의 [내 사진 점검](https://dabin0312.github.io/InFrame/#own-data)에 같은 소화기를 다른 위치에서 찍은 사진을 차례로 넣으면, 브라우저에서 재촬영 안내와 두 시점의 압력 판독 근거를 확인할 수 있습니다. [v9 릴리스](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)

## 이전 탐색 실험

[OVSegDT ObjectNav](https://dabin0312.github.io/InFrame/objectnav.html) · [SLAM 및 H4](https://dabin0312.github.io/InFrame/h4-project.html) · [내 영상으로 의미 지도 만들기](https://dabin0312.github.io/InFrame/demo/) · [Go2 모의 연결](https://dabin0312.github.io/InFrame/go2-edu.html) · [단계별 실행 기록](RUNBOOK.md) · [자료 출처](DATA-NOTICES.md)
