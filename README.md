# InFrame

자유 입력한 물체 이름과 전방 RGB를 받아 실내에서 탐색하고, 첫 STOP 사진으로 목표 도달을 검증하는 ObjectNav 프로젝트입니다.

[프로젝트 페이지](https://dabin0312.github.io/InFrame/) · [123개 조건의 세 정책 비교](https://dabin0312.github.io/InFrame/navigation.html) · [내 영상으로 의미 지도 만들기](https://dabin0312.github.io/InFrame/demo/)

## OVSegDT 기반 탐색

SigLIP으로 목표 이름을 인코딩하고 YOLOE가 목표 마스크를 추정합니다. OVSegDT 기반 정책은 시각 특징과 행동 이력을 이용해 전진·좌회전·우회전·위 보기·아래 보기·STOP 중 하나를 선택합니다. Habitat-Sim은 선택한 행동으로 다음 RGB를 렌더링합니다. 목표 좌표와 거리 정보는 교사 시범 생성과 채점에 사용합니다.

InFrame은 접근 시범과 같은 시야의 기기 교체·제거 영상을 이용해 행동 점수를 보정했습니다. 공개 페이지에서 개발 주택 Y와 미사용 주택 Z의 경로, 첫 STOP 또는 시간 초과 사진, 전진 차단을 확인할 수 있습니다. 이번 보정은 커피메이커 목표에 초점을 두었습니다. [공식 OVSegDT](https://github.com/CognitiveAISystems/OVSegDT) · [실험 집계](nav22/summary.csv) · [369개 주행 기록표](nav22/runs.csv)

## 영상 지도와 H4 비교 실험

- **Try your own data**는 업로드한 영상에서 카메라 경로, 목표의 지도 위치, 관측 사진을 연결합니다. 실영상 소화기 정지는 H4로 평가하고 다른 목표는 연속 관측 조건을 사용합니다. [브라우저에서 실행](https://dabin0312.github.io/InFrame/demo/)
- **H4**는 Castle의 교사 시범에서 출발한 이전 비교 정책입니다. 최근 RGB 네 장과 목표 이름을 입력받습니다. [Castle 주행](https://dabin0312.github.io/InFrame/demo/search.html) · [SLAM·실영상·시뮬레이션 기록](https://dabin0312.github.io/InFrame/h4-project.html)
- **Go2**는 H4를 모의 어댑터에 연결해 행동 일치, 속도 제한, 입력 단절 시 정지를 검증했습니다. OVSegDT의 Go2 연결과 실기 주행은 후속 단계입니다. [모의 연결](https://dabin0312.github.io/InFrame/h4nav/go2-parity.html) · [속도 제한 폐루프 실험](https://dabin0312.github.io/InFrame/h4nav/closed-loop.html)

## 로컬에서 보기

저장소 루트에서 다음 명령을 실행한 뒤 브라우저에서 `http://localhost:8000/`을 엽니다. 웹 비교 화면은 저장된 실험 기록을 재생합니다.

```sh
python3 -m http.server 8000
```

[H4 단계별 재현 절차](RUNBOOK.md) · [이전 H4 릴리스](https://github.com/Dabin0312/InFrame/releases/tag/v0.7.0) · [데이터 출처와 조건](DATA-NOTICES.md)
