# InFrame · 실내 소화기 점검

가천대학교 인공지능학과 P실무프로젝트 AI 2분반 6조. 사족보행 로봇이 지도에 등록한 소화기에 접근해 압력계와 내용연한을 촬영합니다. 담당자가 근거 사진과 함께 이상 알림, 재점검, 정상 기록을 확인할 수 있도록 기기별 이력을 남깁니다.

[프로젝트 페이지](https://dabin0312.github.io/InFrame/) · [발표자료 PDF](https://dabin0312.github.io/InFrame/inspection/study/presentation.pdf) · [사진 압력 점검 체험](https://dabin0312.github.io/InFrame/#own-data)

## 두 층 모의 순찰

MuJoCo에서 층마다 소화기 두 대를 방문하고 같은 층의 출발점으로 돌아왔습니다. 네 기기 모두 등록 번호와 일치했고, 압력 이상 알림 한 건과 재점검 세 건을 남겼습니다. 1층의 10.4 m와 2층의 12.4 m는 각 층에 등록한 두 소화기 사이의 직선거리입니다. [57초 영상과 경로](https://dabin0312.github.io/InFrame/#patrol) · [기기별 실행 기록](inspection/study/patrol.json)

## 검증 결과

| 자료 | 평가 단위 | 결과 |
|---|---|---|
| 촬영 방식 비교 | 배치 3종 × 기기 2대 × 가시 조건 3종 | 매번 이동과 필요시 이동 모두 9/18 정답. 조건당 평균 주행·판독 시간 455초와 366초 |
| 새 배치 추가 시험 | 3곳의 6조건 | 한 장 촬영과 두 이동 방식 모두 1/6 정답. 이상 조건 3건은 모두 보류 |
| Habitat 성 내부·아파트 | 계기가 보이는 판독 기회 | 장면별 30/30 정답. 계기 가림 12건 모두 보류, 기기 제거 12회 오보고 0건 |
| 시설 소화기 사진 | 기준 압력과 일치한 기기 수 | 개선 모델이 기존 11/12, 개발용 3/3, 개발 후 첫 평가 2/2 정답 |
| 학교 휴대전화 사진 | 제조번호 004902·004152, 기기당 4회 촬영 | 한 대는 한 장에서만 압력을 판독했고 다른 한 대는 결과가 엇갈림. 내용연한은 7/8장에서 2031년 12월 판독 |

[검증표](https://dabin0312.github.io/InFrame/#results) · [학교 사진별 판독](https://dabin0312.github.io/InFrame/#school) · [로봇 카메라 화질 추정과 실주행 계획](https://dabin0312.github.io/InFrame/#go2)

## 재현 자료

브라우저의 사진 체험은 압력 판독을 실행합니다. 프로젝트 페이지의 학교 실험 항목에서 실제 휴대전화 촬영과 로봇 카메라 화질 추정을 비교할 수 있습니다. 학교 Go2 실주행은 다음 검증 단계입니다.

- [학습·판독 흐름](https://dabin0312.github.io/InFrame/#method)
- [Habitat 영상과 경로](https://dabin0312.github.io/InFrame/#replay) · [실행별 기록](inspection/episodes.json)
- [브라우저 압력 판독기](inspection/browser/README.md) · [v9 코드와 녹화 자료](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)
- [발표 영상 목록](inspection/FILM.md) · [원자료 출처](DATA-NOTICES.md)

저장소 루트에서 기존 Habitat 및 설치 사진 평가를 재집계하고 프로젝트 페이지를 로컬에서 열 수 있습니다.

```sh
python3 inspection/verify.py
python3 -m http.server 8000
```

## 이전 탐색 실험

[OVSegDT ObjectNav](https://dabin0312.github.io/InFrame/objectnav.html) · [Semantic SLAM·H4](https://dabin0312.github.io/InFrame/h4-project.html) · [Go2 모의 연결](https://dabin0312.github.io/InFrame/go2-edu.html) · [단계별 재현 기록](RUNBOOK.md)
