# 실험 기록

| 실험 | 원자료 | 집계 기준 |
|---|---|---|
| MuJoCo 두 층 | [층별 요약](patrol.json) · [1층](floor-1-mission.json) · [2층](floor-2-mission.json) · [전체 기록](mujoco-records.zip) | 기기 식별은 4대, 복귀는 층별 2회 |
| 촬영 정책 | [조건](protocol.json) · [72회 실행](trials.csv) · [집계](strategies.json) | 18개 조건에서 같은 첫 화면으로 4가지 전략 비교 |
| 별도 배치 | [조건](additional-protocol.json) · [18회 실행](additional-trials.csv) | 6개 조건 × 3가지 전략, 정차 위치당 한 장 |
| 시설 사진 | [모델별 기기 판독](facility-results.json) | old 12대, a 개발용 3대, b 첫 평가 2대. extra와 control은 별도 대조군 |
| 학교 사진 | [기기별 촬영 순서](https://dabin0312.github.io/InFrame/#school) | 004152는 첫 장에서 종료, 004902는 두 번 보류 후 세 번째 장에서 종료. 날짜는 원본 8장 중 7장 인식 |

[모델 구조](framework.png) · [집계 검증](../check_results.py) · [시연 영상](../FILM.md)

모든 압력 판정은 사진 속 지침과 녹색 띠의 상대 위치를 뜻합니다. 범위 이탈과 판독 보류를 구분하며 실제 압력 측정과 정비 판단은 담당자가 수행합니다.
