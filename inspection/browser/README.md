# 브라우저 사진 점검

[내 사진으로 실행](https://dabin0312.github.io/InFrame/#own-data)에서 사진을 선택하거나 끌어 놓습니다. 사진과 예시는 같은 Web Worker를 거칩니다. 모델과 실행 도구를 같은 출처에서 내려받으며 사진은 기기 메모리에서 처리합니다.

ETH ASL 계기 검출기와 InFrame LandmarkNet을 v9 릴리스 가중치에서 ONNX로 내보냈습니다. 검출기는 512×512 레터박스 입력을, 랜드마크 모델은 96×96 회전·반전 크롭을 받습니다. OpenCV DNN으로 추론하고 바늘과 표시 띠를 원본 픽셀에서 대조합니다. 웹판에는 금속 바늘, 유색 바늘, 흰 계기 및 랜드마크 판독 분기를 넣었습니다. 작은 계기, 복수 후보, 불충분하거나 충돌하는 판독은 보류합니다. 웹 체험은 방문자가 같은 기기임을 확인한 사진들을 한 점검으로 묶습니다. [v9 소스와 가중치](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)

## 재촬영과 점검 결과

첫 사진에서 계기의 크기와 기울기, 표시 띠의 색, 바늘 대비, 밝게 번진 쪽을 확인해 다음 촬영 위치를 제안합니다. 각도는 사용자가 이동해 볼 상대 각도입니다. 사진은 각각 따로 판독합니다. 이전 사진을 보류했을 때는 새 사진의 계기 주변 특징으로 이전 원본에서 위치를 다시 찾고, 위치가 충분히 일치하면 이전 원본 픽셀에서 바늘 끝과 띠를 다시 측정합니다. 결과가 일치하는 두 시점이 있으면 범위 안 또는 현장 이상 확인 필요로 기록합니다. 판독이 충돌하거나 근거가 한 장뿐이면 재확인으로 남깁니다. 한 시점만 읽힌 경우에는 세 번째 사진을 추가할 수 있습니다. 파일 이름이 바뀐 중복 이미지도 픽셀 축소본으로 검사합니다. 현장 기기 ID는 사용자가 표찰로 확인합니다.

실제 두 시점 예시는 기존 평가에 사용한 영상의 서로 다른 촬영 시각에서 가져온 사진입니다. 첫 사진만 보고 촬영 방향을 제안합니다. 예시 버튼으로 여는 후속 사진은 원본 영상에 기록된 순서입니다.

| 같은 기기 | 시각(초) | 출처 |
|---|---|---|
| 선실 벽걸이 소화기 | 9.20 → 10.50 → 11.90 | [연속 접근 영상](https://www.youtube.com/watch?v=3fSzURv-uo4&t=9s) |
| 주황 표찰이 달린 정비대 소화기 | 174.32 → 179.22 | [정비대 영상](https://www.youtube.com/watch?v=ivPed7SZZOo&t=174s) |

## 기타 예시와 실행 환경

- 공개 대학 사진은 한국해양대 점검표의 K356입니다. [원본 356쪽](https://www.kmou.ac.kr/old_data/mv_safe_notice_final_2016.pdf#page=356)
- 정상 참조 예시는 정비대 영상 165초에서 계기 주변을 자른 사진입니다. 주황색 표찰이 붙은 기기의 측정 바늘과 녹색 띠를 확인할 수 있습니다. [원본 영상](https://www.youtube.com/watch?v=ivPed7SZZOo&t=165s)
- 가림 예시는 공개한 Castle의 계기를 가린 실행에서 마지막 카메라 사진을 사용합니다. [장면 출처](../../DATA-NOTICES.md)
- Pyodide 0.29.3의 코어와 공식 NumPy·OpenCV 휠을 사용합니다. 배포 파일과 패키지 해시는 pyodide-lock.json에 있습니다. [Pyodide 릴리스](https://github.com/pyodide/pyodide/releases/tag/0.29.3) · [ETH ASL Analog Gauge Reader](https://github.com/ethz-asl/analog_gauge_reader)

저장소 루트에서 `python3 -m http.server 8000`을 실행하고 `http://localhost:8000/#own-data`를 엽니다. 웹 서버는 `.wasm`을 `application/wasm`으로 제공해야 합니다.
