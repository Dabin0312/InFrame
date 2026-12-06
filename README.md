# InFrame — 자율주행 사족로봇을 이용한 실내 소화기 점검 보조

시설 담당자는 순찰할 때마다 소화기 한 대씩 가까이 가서 작은 바늘이 녹색 띠 안에 있는지 확인합니다. InFrame은 이 과정을 로봇에 맡깁니다. **소화기를 찾아가 같은 기기의 압력계를 두 시점에서 찍고, 압력 이상이 의심되는 기기만 담당자 점검 요청으로 남깁니다.** 정상은 순찰 일지에 기록하고, 사진 근거가 부족하면 재촬영합니다.

[프로젝트 페이지](https://dabin0312.github.io/InFrame/) · [25초 실험 영상](https://dabin0312.github.io/InFrame/inspection/inspection-review.mp4) · [내 소화기 사진으로 점검](https://dabin0312.github.io/InFrame/#own-data)

## 한 번의 순찰에서 무엇이 남을까?

Castle 시뮬레이션의 같은 순찰에서 **E01은 정상 기록**, **E02는 담당자 점검 요청 대상**이 됐습니다. 아래 세 장은 모두 E02입니다.

| 소화기 발견 · 2스텝 | 시점 A · 20스텝 | 시점 B · 35스텝 |
|:---|:---|:---|
| ![Castle E02의 첫 판독 사진](inspection/castle-installed-first.jpg) | ![시점 A에서 접근한 E02](inspection/castle-e02-view-a.jpg) | ![시점 B에서 다시 본 E02](inspection/castle-installed-last.jpg) |
| 계기가 작아 판독 보류 | 가까이서 표시 범위 밖 판독 | 다른 위치에서도 범위 밖 확인 |

점검 요청에는 **기기 ID, 지도 위치, 두 시점의 사진**을 묶습니다. 담당자는 어느 기기를 찾아가 무엇을 확인해야 하는지 알 수 있습니다. 압력 이상 여부는 바늘과 제조사 표시 띠의 위치 관계로 판독합니다. [영상과 동기화한 이동 경로](https://dabin0312.github.io/InFrame/#replay) · [촬영 스텝과 좌표](inspection/patrol-traces.json)

## 어디까지 검증했나?

| 환경 | 검증한 내용 | 결과 |
|---|---|---|
| Habitat-Sim · Castle, Apartment | 같은 소화기의 첫 사진과 이동·재촬영 후 정답 비교 | **4/60 → 60/60**. 가린 계기의 상태 보고 **0/12**, 기기 제거 후 보고 **0/12** |
| 공개 설치 실사진 · v9 고정 후 평가 | 이상 기기 5대, 정상 참조 1대 | 이상 **4/5** 검출, 1대 보류. 범위 밖→정상 **0/5**, 정상 오알림 **0/1** |
| 학교 Go2 EDU · 실기 예정 | 실제 복도에서 기기별 자율 접근·두 시점 촬영·담당자 수신을 한 번의 순찰로 검증 | 현장 점검자의 판정과 대조할 예정 |

시뮬레이션 분모 60은 두 장면의 48회 순찰에서 얻은 **판독 가능한 기기별 기회**입니다. 장면별 3개 배치, 2개 출발 자세, 4개 조건(설치·상태 교환·가림·제거)을 사용했고 기기당 이동 예산은 220스텝입니다. 실사진은 사진에 찍힌 계기의 판독을 평가했습니다. 별도의 기존 정상 사진 40장에서는 오알림이 1건 있었습니다. [시뮬레이션 실행별 기록](inspection/episodes.json) · [실사진과 참조 판정](inspection/photos.json) · [기존 사진 회귀 평가](inspection/archive.json)

## 구현과 실기 준비

- **탐색·개체 등록** — 시뮬레이션에서 전방 RGB-D와 카메라 자세로 소화기 관측을 지도에 연결하고, 같은 기기를 ID로 추적합니다.
- **시점 선택·압력 판독** — 계기가 작으면 접근하고 반사나 기울기로 바늘과 띠가 불분명하면 촬영 방향을 바꿉니다. v9는 계기 검출과 랜드마크 추정, 원본 픽셀에서의 바늘·눈금 측정을 결합합니다. [프레임워크](https://dabin0312.github.io/InFrame/#method) · [v9 판독 코드](inspection/pigment_inspection.py)
- **Go2 배포 준비** — 기기 대여 전에 모의 센서로 ROS 2 복도 왕복 녹화·좌표 연결 검사와 카메라 수신을 시험했습니다. 학교에서는 센서 확인 → 조종기 왕복으로 지도 데이터 수집 → 자율 접근·재촬영 → 이상 요청 수신 순서로 검증합니다. [실기 검증 계획](https://dabin0312.github.io/InFrame/#go2)

## 직접 실행하기

브라우저에서는 같은 소화기를 다른 위치에서 찍은 사진을 한 장씩 넣어 두 판독의 근거를 볼 수 있습니다. 웹 체험에는 v9의 계기 검출·랜드마크 모델과 브라우저용 판독 분기를 사용했습니다. 전체 Python v9 가중치와 120개 시뮬레이션 녹화 구간은 릴리스에 있습니다. [두 시점 사진 체험](https://dabin0312.github.io/InFrame/#own-data) · [웹판 구현](inspection/browser/README.md) · [판독기·전체 녹화 다운로드](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)

저장소 루트에서 검증 수치를 재집계하고 로컬 페이지를 엽니다.

```sh
python3 inspection/verify.py
python3 -m http.server 8000
```

[로컬 페이지 열기](http://localhost:8000/) · [최종 발표 영상 구성·촬영 목록](inspection/FILM.md) · [자료 출처](DATA-NOTICES.md)

이전 탐색 실험은 [OVSegDT ObjectNav](https://dabin0312.github.io/InFrame/objectnav.html), [Semantic SLAM·H4](https://dabin0312.github.io/InFrame/h4-project.html), [Go2 모의 연결](https://dabin0312.github.io/InFrame/go2-edu.html), [단계별 재현 기록](RUNBOOK.md)에서 확인할 수 있습니다.
