# InFrame 점검 실험

최종 발표에 사용한 두 층 모의 순찰 기록과 촬영 방식 비교는 [study](study/)에 있습니다. 아래 자료는 Habitat 근거리 실험과 v9 압력 판독기의 공개 실행 기록입니다.

[점검 시연과 촬영 근거](https://dabin0312.github.io/InFrame/) · [코드와 녹화 자료](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)

`episodes.json`은 Castle·Apartment에서 같은 배치와 시작 자세로 실행한 v8·v9의 기기별 판정 기록입니다. `photos.json`에는 공개 실사진의 참조 상태, 원본 SHA-256, 출처, 판독 결과와 재촬영 요청이 있습니다. `archive.json`은 기존 실사진 67장의 회귀 기록입니다.

저장소 루트에서 `python3 inspection/verify.py`를 실행하면 이 파일들로 60건의 최종 판독, 가림·제거 대조, 미사용 실사진 결과를 다시 집계할 수 있습니다. 녹화 압축 파일에는 전체 120개 주행 구간, 첫 사진, 마지막 사진과 두 버전의 실행 기록이 있습니다.
