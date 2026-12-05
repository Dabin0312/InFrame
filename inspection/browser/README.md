# 브라우저 단일 사진 판독

[내 사진으로 실행](https://dabin0312.github.io/InFrame/#own-data)에서 사진을 선택하거나 끌어 놓습니다. 사진과 예시는 같은 Web Worker를 거칩니다. 모델과 실행 도구를 같은 출처에서 내려받으며 사진은 기기 메모리에서 처리합니다.

ETH ASL 계기 검출기와 InFrame LandmarkNet을 v9 릴리스 가중치에서 ONNX로 내보냈습니다. 검출기는 512×512 레터박스 입력을, 랜드마크 모델은 96×96 회전·반전 크롭을 받습니다. OpenCV DNN으로 추론하고 바늘과 표시 띠를 원본 픽셀에서 대조합니다. 웹판에는 금속 바늘, 유색 바늘, 흰 계기 및 랜드마크 판독 분기를 넣었습니다. 작은 계기, 복수 후보, 불충분하거나 충돌하는 판독은 보류합니다. 이 단일 사진 데모와 전체 v9 순찰 시스템은 평가 범위가 다릅니다. [v9 소스와 가중치](https://github.com/Dabin0312/InFrame/releases/tag/inspection-v9)

- 공개 대학 사진은 한국해양대 점검표의 K356입니다. [원본 356쪽](https://www.kmou.ac.kr/old_data/mv_safe_notice_final_2016.pdf#page=356)
- 정상 참조 예시는 정비대 영상 165초에서 계기 주변을 자른 사진입니다. 주황색 표찰이 붙은 기기의 측정 바늘과 녹색 띠를 확인할 수 있습니다. [원본 영상](https://www.youtube.com/watch?v=ivPed7SZZOo&t=165s)
- 가림 예시는 공개한 Castle의 계기를 가린 실행에서 마지막 카메라 사진을 사용합니다. [장면 출처](../../DATA-NOTICES.md)
- Pyodide 0.29.3의 코어와 공식 NumPy·OpenCV 휠을 사용합니다. 배포 파일과 패키지 해시는 pyodide-lock.json에 있습니다. [Pyodide 릴리스](https://github.com/pyodide/pyodide/releases/tag/0.29.3) · [ETH ASL Analog Gauge Reader](https://github.com/ethz-asl/analog_gauge_reader)

저장소 루트에서 `python3 -m http.server 8000`을 실행하고 `http://localhost:8000/#own-data`를 엽니다. 웹 서버는 `.wasm`을 `application/wasm`으로 제공해야 합니다.
