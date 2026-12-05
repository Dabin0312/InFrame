# 데이터 출처와 배포 조건

| 자료 | 배포본에 포함한 부분과 변경 사항 | 제작자·원본·조건 |
|---|---|---|
| Habitat Synthetic Scenes Dataset (HSSD-200) | Habitat-Sim에서 렌더링한 전방 RGB, 변경·제거 대조 장면, 주행 가능 바닥과 경로 지도. 웹 표시용으로 이미지 크기와 압축을 조정했다. | Khanna et al., CVPR 2024. [프로젝트](https://3dlg-hcvc.github.io/hssd/) · [HSSD-Hab](https://huggingface.co/datasets/hssd/hssd-hab) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) |
| 7-Scenes Fire | 재현에 필요한 일부 등록 RGB·깊이·자세, 카메라 파라미터, 파생 마스크·사진 연결·충돌 지도·근접 주행. 원본 프레임 이름을 유지했다. | Microsoft Research, *Scene Coordinate Regression Forests for Camera Relocalization in RGB-D Images*, Shotton et al., CVPR 2013. [원본 및 MSR 라이선스](https://www.microsoft.com/en-us/research/project/rgb-d-dataset-7-scenes/) · [등록 RGB-D 배포처](https://3dmatch.cs.princeton.edu/) · [동봉된 라이선스 원문](DATA-LICENSE-7SCENES.rtf) |
| The King’s Hall, Skokloster Castle | Habitat 스캔 좌표를 변환하고 실험용 소화기 C, 관측점과 NavMesh를 추가했다. 주행 사진·영상은 이 수정 장면에서 렌더링했다. | Skoklosters slott. [원본 스캔](https://sketchfab.com/3d-models/the-king-s-hall-d18155613363445b9b68c0c67196d98d) · [Habitat 배포본](https://huggingface.co/datasets/ai-habitat/habitat_test_scenes) · [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) |
| Korean Fire Extinguisher 01 | 크기·방향·위치를 장면에 맞춰 배치하고 렌더링했다. | UM JOORIN / Poly Haven. [원본·CC0](https://polyhaven.com/a/korean_fire_extinguisher_01) |

MSR 7-Scenes 데이터에는 동봉한 비상업 연구 이용 조건이 적용된다. 외부 모델·라이브러리에는 각 배포자의 조건이 적용된다. [ORB-SLAM3](https://github.com/UZ-SLAMLab/ORB_SLAM3) · [Grounding DINO](https://github.com/IDEA-Research/GroundingDINO) · [SAM 2](https://github.com/facebookresearch/sam2) · [Habitat-Sim](https://github.com/facebookresearch/habitat-sim) · [Unitree SDK2 Python](https://github.com/unitreerobotics/unitree_sdk2_python)

최신 주행 비교에는 [OVSegDT](https://github.com/CognitiveAISystems/OVSegDT)의 공개 체크포인트와 InFrame이 학습한 정책의 결과가 포함된다.

## 소화기 순찰 및 압력 점검

Castle과 Apartment_1의 주행 영상은 Habitat-Sim에 소화기와 표시 압력계를 추가해 렌더링한 카메라 기록입니다. Castle 원본 크레디트는 위 표와 같습니다. [Habitat 테스트 장면](https://huggingface.co/datasets/ai-habitat/habitat_test_scenes)

대학 사진 비교는 발행 기관의 원본을 확대하고 검출 영역을 표시했습니다. 기기별 판정과 원본 위치를 함께 제공합니다. [한국해양대 2017](https://www.kmou.ac.kr/old_data/mv_safe_notice_final_2017_1.pdf) · [한국해양대 2016](https://www.kmou.ac.kr/old_data/mv_safe_notice_final_2016.pdf) · [신한대](https://www.shinhan.ac.kr/bbs/kr/197/90886/download.do) · [기타 현장·교육 사진의 개별 출처](inspection/photos.json)

압력 판독에 활용한 외부 구현은 [ETH ASL Analog Gauge Reader](https://github.com/ethz-asl/analog_gauge_reader), [Open Gauge Reader](https://github.com/denys-cherniavskyi/open-gauge-reader) 및 [SmolVLM-256M](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct)입니다. 릴리스에 해당 모델 카드와 라이선스를 동봉했습니다.
