# NiceGUI 브라우저 회귀검사

`tests/browser/navigation.spec.mjs`는 Snowball 1~7, 계좌 화면, Functions 1~15를
데스크톱과 모바일 화면에서 직접 엽니다. 다음 항목을 자동 확인합니다.

- HTTP 500 및 NiceGUI Server error 부재
- 브라우저 JavaScript 오류 부재
- 화면별 제목과 계산 실행 버튼 표시
- 알 수 없는 기능의 통제된 오류 화면
- 고정 시세를 사용한 Functions 1·2·3·5·6·7 실제 계산
- 다중 종목 검색·추가와 정적 포트폴리오 비중 입력
- VOO 벤치마크, 비율 조합 표, 정규분포·Bootstrap 시뮬레이션
- 가격 추이·수익률·MDD 그래프와 탭 전환
- Snowball 1·2 공통 결과의 MDD·월별 수익률·리밸런싱·원시값·데이터·설정 전환
- 각 계산 결과의 새로고침 뒤 복원

## 로컬 실행

Python 의존성을 설치한 환경에서 다음 명령을 실행합니다.

```powershell
npm ci
npx playwright install chromium
npm run test:browser
```

테스트가 NiceGUI 서버를 `127.0.0.1:8091`에서 자동으로 시작합니다. 이미 실행 중인
서버나 Render 배포본을 검사하려면 `SMOKE_BASE_URL`을 지정합니다.

```powershell
$env:SMOKE_BASE_URL='https://sb9959.onrender.com'
npm run test:browser
```

실패하면 `test-results`와 `playwright-report`에 스크린샷·동영상·브라우저 추적이
남습니다. GitHub Actions에서도 같은 자료를 7일 동안 artifact로 보관합니다.

고정 fixture 계산은 로컬 서버 및 GitHub Actions에서만 활성화됩니다. Render 주소처럼
`SMOKE_BASE_URL`을 지정한 검사는 운영 데이터를 변경하지 않고 화면 진입만 확인합니다.
현재 총 64개 브라우저 검사를 실행합니다. Functions 4·8~15와 Snowball 계산은
화면 진입을 우선 보장하며, 외부 API별 고정 fixture를 추가하면서 실제 계산 시나리오를
같은 방식으로 순차 확대합니다.
