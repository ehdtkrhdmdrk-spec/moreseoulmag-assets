# 데스크톱 접속 시 밀린 작업 (운영자가 "밀린 작업 해줘"라고 하면 순서대로 진행)

1. [완료 12/8 23:53 운영자 본인확인] Meta API 차단 해결 (12/8 08:00부터 "API access blocked", code 200 / subcode 5258005)
   - 휴대폰 인스타 앱 계정 확인 팝업 여부 확인
   - developers.facebook.com → moreseoul-insights(1149005294537917) 알림·제한 확인
   - business.facebook.com → 계정 품질 확인, 제한 있으면 검토 요청
   - 해결 후 시스템 사용자 토큰 재발급 → 운영자가 IG_TOKEN 시크릿 교체 → check 모드 점검
   - publish-reels·collect-competitors 워크플로 재활성화 (현재 disable)
   - 재발 방지: publish-reels를 10분 cron 대신 게시 시각에만 실행하도록 변경
2. [완료 12/8 — 이미 moreseoulmag 로그인 상태, site 허용] 내장 브라우저에 instagram.com 로그인 (운영자 직접) + 접속 허용
3. [완료 12/8] 운영자 공유 레퍼런스 확인·LEARNINGS 기록
   - https://www.instagram.com/reel/DgXCKZSOmiZ/ (12/8 공유)
4. 12/8 08:00 릴스 인사이트 확인 → LEARNINGS 반영
