# InFrame · 실내 소화기 점검 보조

가천대학교 인공지능학과 P실무프로젝트 AI 2분반 6조

공장 설비동이나 물류센터에서는 담당자가 긴 동선을 반복해서 걸으며 기기별 상태를 기록합니다. InFrame은 사족보행 로봇 **Unitree Go2 EDU**가 등록된 소화기를 찾아 촬영하고, 담당자가 이상이 의심되는 기기와 판독이 어려운 항목을 근거 사진으로 확인할 수 있게 합니다.

[프로젝트 페이지](https://dabin0312.github.io/InFrame/) · [MuJoCo 순찰 영상](https://dabin0312.github.io/InFrame/#patrol) · [사진 압력 점검 체험](https://dabin0312.github.io/InFrame/#own-data) · [Go2 실행 자료](https://dabin0312.github.io/InFrame/#go2) · [전체 시연 영상](inspection/FILM.md)

## 전체 프레임워크

[![등록 위치 확인부터 기기별 판독과 재촬영, 결과 저장까지의 흐름](inspection/study/framework.png)](https://dabin0312.github.io/InFrame/#method)

1. **이동과 식별** — 지도에 등록한 정차 지점으로 이동합니다. 카메라에서 찾은 소화기와 벽면 좌표를 대조해 사진을 기기별로 연결합니다.
2. **압력계** — YOLO로 계기판을 찾습니다. SmolVLM-256M의 SigLIP 시각 인코더에서 추출한 특징으로 합성곱 신경망이 바늘의 중심과 끝, 녹색 띠의 양 끝을 예측합니다. 네 점의 위치와 원본의 색·선을 대조해 압력 표시를 판독합니다.
3. **내용연한** — 한국어 PP-OCRv5로 ‘내용연한’과 연월을 찾아 제조일과 구분합니다.
4. **재촬영과 기록** — 범위 안과 밖 모두 결과가 확정되면 해당 항목의 촬영을 끝냅니다. 근거가 부족한 항목만 다시 보고, 끝까지 읽지 못한 항목은 보류합니다. 기기별 기록에 사진과 후속 확인 사항을 남깁니다.

[Go2 실기기 소스](inspection/go2/) · [학습·평가 코드](inspection/) · [브라우저 판독기](inspection/browser/) · [원자료 출처](DATA-NOTICES.md)

## 순찰과 판독 성능

[MuJoCo 두 층 순찰](https://dabin0312.github.io/InFrame/#patrol)에서는 층마다 소화기 두 대를 방문하고 같은 층의 출발점으로 돌아왔습니다. 네 대 모두 [지도에 등록한 기기](https://dabin0312.github.io/InFrame/#routes)와 일치했고, 압력 이상 알림 1건과 재점검 기록 3건을 남겼습니다.

### 촬영 방식 비교

MuJoCo에서 배치 3종, 소화기 2대, 가시 조건 3종을 조합해 18개 조건을 시험했습니다. 매번 이동한 경우와 판독을 보류했을 때만 이동한 경우 모두 **18건 중 9건**을 맞혔습니다. 보류 시에만 이동하자 두 번째 위치 방문은 **4회**, 조건당 평균 시간은 **89초** 줄었습니다.

| 촬영 방식 | 압력 판독 정답 | 두 번째 위치 방문 | 조건당 평균 시간 |
|---|---:|---:|---:|
| 한 장 촬영 | 1/18 | 0회 | 49초 |
| 제자리 연속 촬영 | 4/18 | 0회 | 140초 |
| 매번 이동 | 9/18 | 18회 | 455초 |
| **판독 보류 시에만 이동** | **9/18** | **14회** | **366초** |

평균 시간은 시뮬레이션 주행 시간과 컴퓨터 판독 시간을 합한 값입니다. [18개 조건별 기록](inspection/study/trials.csv)에서 제자리 연속 촬영으로 읽지 못한 14건 중 5건을 이동 후 추가로 판독했습니다. 이 중 4건은 계기가 일부 가려진 경우였습니다.

[새 배치 3곳의 추가 시험](inspection/study/additional-trials.csv)에서는 위치당 한 장씩 촬영했습니다. 한 장 촬영과 두 이동 방식 모두 6건 중 1건만 맞혔고, 이상 조건 3건은 모두 보류했습니다.

### 근거리 점검과 시설 사진

- [Habitat-Sim 근거리 점검](https://dabin0312.github.io/InFrame/#replay)에서 계기가 보일 때는 성 내부와 아파트에서 각각 30건 모두 맞혔습니다. 가림 12건은 모두 보류했고, 소화기를 치운 12회에는 기기가 있다고 보고한 사례가 없었습니다.
- [시설 소화기 평가](https://dabin0312.github.io/InFrame/#results)에서 기존 12대 중 압력 범위를 맞힌 기기 수가 **10대(직전 v9)에서 11대(개선 v9)**로 늘었습니다. 개선 v9은 개발용 3대와 개발 후 처음 평가한 2대도 모두 맞혔습니다. [기기별 판독 기록](inspection/study/facility-results.json) · [선실·정비대 촬영 영상](https://dabin0312.github.io/InFrame/#field)

## 실기기 검증사진

학교에 설치된 소화기 두 대의 사진으로 Go2에 적용한 압력계·내용연한 판독 기능을 검증했습니다. 관리번호 표찰이 없어 라벨의 제조번호로 구분했습니다. 기기별 원본 4장에 촬영 종료 규칙을 적용해 처음 판독에 성공한 시점까지만 표시했습니다.

| 제조번호 | 첫 촬영 | 두 번째 촬영 | 세 번째 촬영 |
|---|---|---|---|
| `004152` | <img src="inspection/study/004152-1.jpg" width="100" alt="004152 첫 촬영 압력계"><br>**범위 안 · 종료** | — | — |
| `004902` | <img src="inspection/study/004902-1.jpg" width="100" alt="004902 첫 촬영 압력계"><br>판독 보류 | <img src="inspection/study/004902-2.jpg" width="100" alt="004902 두 번째 촬영 압력계"><br>판독 보류 | <img src="inspection/study/004902-3.jpg" width="100" alt="004902 세 번째 촬영 압력계"><br>**범위 안 · 종료** |

내용연한은 원본 8장 중 7장에서 **2031년 12월**로 읽었습니다. 압력 판독은 사진 속 바늘과 녹색 띠의 위치를 기준으로 합니다. 전체 사진을 따로 비교했을 때 `004152`는 촬영 각도에 따라 결과가 달라 실제 압력을 현장에서 확인해야 합니다.

[원본 8장 판독과 거리별 화질 비교](https://dabin0312.github.io/InFrame/#school) · [내 사진으로 압력 점검](https://dabin0312.github.io/InFrame/#own-data)

## 실행과 재집계

[전체 현장키트](https://github.com/Dabin0312/InFrame/releases/tag/go2-fieldkit-v1)에 실기기 실행 파일과 모델, 설정을 포함했습니다. [실험별 기록](inspection/study/)과 [MuJoCo 소스](inspection/simulation-source.zip)는 별도로 제공합니다. 시뮬레이션 재실행과 학습에는 해당 환경과 외부 데이터가 필요합니다.

저장소 루트에서 Python 표준 라이브러리로 공개 기록을 검증할 수 있습니다. 마지막 명령을 실행한 뒤 브라우저에서 http://localhost:8000 을 열면 프로젝트 페이지가 표시됩니다.

```sh
python3 inspection/verify.py
python3 inspection/check_results.py
python3 -m http.server 8000
```
