# Supercab video bot

## 1. Test video first (no posting)
1. Create a GitHub repository and upload these files, keeping the `.github/workflows` folder.
2. Get a Gemini key (Google AI Studio) and a Pixabay API key.
3. Settings → Secrets and variables → Actions: add secrets `GEMINI_KEY`, `PIXABAY_KEY`.
4. Actions → supercab → Run workflow. Download the `video` artifact and watch it.

## 2. Facebook and Instagram
1. Link your Instagram professional account to your Facebook Page.
2. At developers.facebook.com create a Business app. Grant: pages_show_list, pages_read_engagement,
   pages_manage_posts, publish_video, read_insights, instagram_basic, instagram_content_publish,
   instagram_manage_insights.
3. Add secrets `FB_PAGE_ID`, `IG_USER_ID`, `FB_TOKEN` (a long-lived Page access token).

## 3. Go live
Add a repository **variable** `LIVE` = `true`. To stop everything, delete it.

## YouTube (optional, add later)
Add `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` (scopes youtube.upload and youtube.readonly).
Check that the first upload is public.

## Notes
- GitHub emails you when a run fails (check your notification settings). Timers can run late.
- The two-source check uses `gemini-2.5-flash-lite` (free search). If Google retires it, set another
  RESEARCH_MODEL in the workflow; newer models may need paid search.
- Two sources reduce false stories. They do not prove them.
