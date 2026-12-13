# Go2 EDU 현장키트

[전체 실행 키트 다운로드](https://github.com/Dabin0312/InFrame/releases/download/go2-fieldkit-v1/InFrame-Go2-FieldKit.zip) · [버전 및 체크섬](https://github.com/Dabin0312/InFrame/releases/tag/go2-fieldkit-v1)

이 폴더에는 현장키트의 주행·판독·제어 소스가 있습니다. 실행할 때는 모델, 의존성, 설정과 예제가 함께 있는 릴리스 ZIP을 사용합니다. 압축을 푼 후 README.md와 운영체제별 실행 순서를 먼저 확인합니다.

| 단계 | 코드 | 역할 |
|---|---|---|
| 지도 작성 | [build_school_map.py](build_school_map.py) · [asset_registry.py](asset_registry.py) | 지도와 등록 좌표, 정차 방향 연결 |
| 이동 | [autopatrol.py](autopatrol.py) · [mac_nav.py](mac_nav.py) · [patrol_ros.py](patrol_ros.py) | 등록 순서에 따른 목표점 이동 및 정지 |
| 관측 | [unitree_inputs.py](unitree_inputs.py) · [patrol_search.py](patrol_search.py) | 카메라 입력과 기기 위치 대조 |
| 판독 | [asset_pressure.py](asset_pressure.py) · [inspection_fields.py](inspection_fields.py) | 압력 표시와 내용연한 판정 |
| 재촬영 | [inspection_station.py](inspection_station.py) · [photo.py](photo.py) | 선명도와 시점별 근거를 대조하고 보류 사유를 기록 |
| 기록 | [rounds_board.py](rounds_board.py) | 기기별 사진과 후속 확인 사항 표시 |

## 저장된 사진으로 확인

Ubuntu 22.04 환경에서 전체 실행 키트를 푼 디렉터리로 이동합니다. 다음 예제는 저장된 정비대 사진만 사용합니다.

```bash
bash prepare.sh reader
.venv/bin/python photo.py --asset EXT-01 --images examples/workshop-front-0.png examples/workshop-left-0.png --out visit-01
```

결과는 `visit-01/fields.html`에서 확인합니다. 학교 경로는 마지막 기기에서 정지하고, 층별 MuJoCo 경로는 출발점으로 복귀합니다. 학교 사진의 순차 판독 건수와 시뮬레이터의 이동 시간은 별도로 집계했습니다.
