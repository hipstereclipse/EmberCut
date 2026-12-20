# YouTube in Embercut

Finish the export before opening **Publish to YouTube**. Choose the finished video, review the title, description, tags and category, then choose the audience and AI disclosure. Visibility starts at **Private**. You can also choose **Unlisted** or **Public**.

For the medieval Christmas video, disclose AI use if the generated scene looks real. YouTube exempts clearly stylized fantasy animation. Choose the audience according to who the video was made for. [AI guidance](https://support.google.com/youtube/answer/14328491) · [Audience guidance](https://support.google.com/youtube/answer/9527654)

Check [channel verification and upload limits](https://support.google.com/youtube/answer/71673) before sending a long export. Uploads longer than 15 minutes require a verified channel. The maximum is 12 hours or 256 GB, whichever comes first. The uploader checks file size and the duration reported by FFprobe. Even a tiny amount of audio padding can make a file longer than 12 hours.

## Copy a music track list

Choose **Tools → YouTube music credits** for the current edit, or **Credits…** inside **Arrange music** to preview that queue before rendering. In **Publish**, choose **Music credits…** beside **Description**. The list comes from the open project. If you chose a different video file, check that its music matches the edit.

1. Review the timestamps, titles, artists, composers and license names. The list follows audible music on A1–A5. It skips muted placements, silent songs, disabled lanes and library effects. Each song in a themed set has its own timestamp.
2. By default you get the first pass of each clip, including intentional duplicate entries. **List loop repeats** expands repeated clips on the timeline. An export that repeats the entire film uses the same credits for each pass. **Source links** adds public song and license links below the track list. Long lists can open with links off to fit the description.
3. Add any required credits for imported audio directly in the preview, including artist, source, license and details of changes as applicable. An imported file may also be narration or an effect. Remove unrelated entries. Review the rights to the recordings before publishing.
4. **Copy credits** puts the text on the clipboard. **Save .txt…** saves the full list locally. In **Publish**, **Add to description** appends the credits, preserves the existing text and checks the [5,000-character limit](https://support.google.com/youtube/answer/57407?hl=en). None of these actions uploads a video.

Timestamps mark each song's position in the arrangement, adjusted for source trims, playback speed and crossfades. Within a queue they mark the end of the overlap with the previous song. An incoming song may be audible a few seconds earlier. [YouTube chapters](https://support.google.com/youtube/answer/9884579?hl=en) also require a first timestamp of 00:00 and at least three ascending markers at least ten seconds apart. A track list can still be useful if your music starts later or overlaps on several lanes.

## Upload manually with YouTube Studio

1. Select **Save details…**. A text file is convenient for copying fields into Studio. JSON is available for other tools.
2. Select **Open Studio ↗**. In Studio, choose **Create → Upload videos** and select the exported video.
3. Copy your details into the form and review audience, AI use, visibility and processing status in Studio. Saving the details and opening Studio leave the video on your computer.

## Set up a Google desktop client

1. In Google Cloud, create or select your project and [enable YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com).
2. Configure [Google Auth Platform](https://console.cloud.google.com/auth/overview) with the app's name, contact address and audience. Add the YouTube upload scope `https://www.googleapis.com/auth/youtube.upload` under Data Access. For an external app in testing, add your channel's Google account under [Audience → Test users](https://console.cloud.google.com/auth/audience).
3. In [Clients](https://console.cloud.google.com/auth/clients), create a **Desktop app** OAuth client. Download the JSON when Google offers it and keep it outside your project folder. Keep the file private. API keys and web application credentials cannot replace it. [Google's desktop OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app)

## Connect a channel for this session

For channel reports, enable the [YouTube Analytics API](https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com) in the same project. Under Data Access, add `https://www.googleapis.com/auth/youtube.readonly` and `https://www.googleapis.com/auth/yt-analytics.readonly` alongside the upload scope. Google's [reporting reference](https://developers.google.com/youtube/analytics/reference/reports/query) explains both read permissions.

Open **Insights → Connect channel**, select your Desktop client JSON, then confirm the Google sign-in. Choose the channel you own. This connection requests permission to view the account, read analytics and upload videos. **Connecting never starts an upload.** If you decline analytics or upload access, the corresponding feature will need a separate sign-in. Connecting requires permission to view your YouTube account.

* In **My channel**, select a date range and click **Refresh**. Embercut requests complete calendar days ending yesterday in Pacific time. Recent data may still be processing. Channel totals are queried independently of the table of up to 200 videos ranked by views. Average view duration is displayed as a time, and subscribers gained counts new subscriptions before losses. The length filter changes the video table only. [Channel reports](https://developers.google.com/youtube/analytics/channel_reports) · [Metrics](https://developers.google.com/youtube/analytics/metrics)
* The search table shows up to 25 queries that brought viewers to your channel through YouTube search. YouTube can omit low-volume terms or days. Use **Compare query** to bring a phrase into Topic finder. [Traffic source definitions](https://developers.google.com/youtube/analytics/dimensions)
* In **Topic finder**, enter up to five topics, choose a time window, region and video length range, then select **Compare**. The comparison uses a sample of public videos. The region filters availability. View counts are worldwide and reflect the video's lifetime. Suggested topics come from a local list.

Choose **Disconnect** in Insights to clear the connection from Embercut. Closing the app also ends the session. Remove the grant in [Google account connections](https://myaccount.google.com/connections) to revoke Google's authorization.

## Upload directly

1. Open **Publish**. If you connected a channel with upload permission, check its displayed name. Otherwise select the JSON with **Choose…** under **Direct upload**. This standalone sign-in requests only the upload scope.
2. Select **Review upload…** and check the file, title and visibility. With a connected channel, check the name and channel ID before choosing **Upload now**. Otherwise **Sign in and upload** opens Google in your system browser. Confirm the intended account there. **Once approved, the upload starts immediately.** Subscriber notifications are disabled.
3. Leave Embercut open until YouTube receives the video. Use **View in Studio** to check processing, restrictions and final visibility. If you chose Private, make it public later in Studio when you're ready.

## Interruptions and privacy

Embercut uses the [YouTube Data API](https://developers.google.com/youtube/v3/docs/videos/insert). It sends the selected export, upload details and requested YouTube queries directly to Google. Sign-in uses a temporary loopback address on this computer, a random state and PKCE. The browser needs to run on the same computer. Embercut keeps tokens, the upload session and channel reports in memory. It does not copy the client JSON or put account credentials into saved projects. [YouTube terms](https://www.youtube.com/t/terms) · [Google privacy policy](https://policies.google.com/privacy)

The [resumable transfer](https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol) automatically checks which bytes arrived after temporary connection failures. It can renew access during a long upload. Resuming works while the upload dialog stays active. Closing the app discards the session.

**Cancel upload** stops after the current request. It cannot retract a completed transfer. If the connection drops during the final step or you cancel near the end, check Studio for a video before retrying. For sign-in errors, check your Desktop app JSON, Google test users and API access. Manual upload remains available without a Cloud project.
