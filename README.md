# BuildOS-AI
# Brand Score Module – BuildOS-AI

This module calculates and tracks a user's Personal Brand Score based on social media metrics like engagement, consistency, follower growth, and platform activity.

## Setup Instructions

### Clone the repo
git clone https://github.com/Perimattic/BuildOS-AI.git
cd BuildOS-AI/brand_score

### Create virtual environment:
python3 -m venv venv
source venv/bin/activate

### Install dependencies:
pip install -r requirements.txt

### Running the App
uvicorn main:app --reload

---

## Required Environment Variables

Set these environment variables in your `.env` file or your environment before running the app:

```

DB_NAME
DB_HOST
DB_PORT
DB_USERNAME
DB_PASSWORD

SENDGRID_API_KEY
SENDGRID_EMAIL
GOOGLE_CSE_CX
JWT_SECRET


# Google OAuth for YouTube
GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=https://your-app-url/oauth2callback

# Facebook/Instagram OAuth
FACEBOOK_CLIENT_ID=your-facebook-client-id
FACEBOOK_CLIENT_SECRET=your-facebook-client-secret
FACEBOOK_REDIRECT_URI=https://your-app-url/oauth2callback/instagram

# Instagram Webhook Verification
INSTAGRAM_VERIFY_TOKEN=your-instagram-webhook-token

# YouTube Data API
YOUTUBE_API_KEY=your-youtube-api-key

# Short Link Base URL
SHORT_BASE_URL=https://your-app-url

# Any other secrets required by your deployment
```

---

## Brand Analytics API Endpoints

### Authentication & User Management

#### POST `/users/request-otp`
Request OTP for email verification or password reset.
```json
{
  "email": "user@example.com"
}
```
**Response:**
- Success: `{ "message": "OTP sent successfully to your email", "status": true }`
- User exists: `{ "message": "User already exists and is verified. Please try login instead.", "status": false, "error": "USER_ALREADY_EXISTS" }`
- Error: `{ "message": "Failed to send OTP: ...", "status": false, "error": "OTP_SEND_FAILED" }`

#### POST `/users/signup`
Sign up a new user (requires OTP).
```json
{
  "name": "John Doe",
  "email": "user@example.com",
  "password": "password123",
  "otp": "123456"
}
```
**Response:**
- Success: `{ "message": "User created successfully", "status": true, "userId": 1, "token": "..." }`
- Invalid email: `{ "message": "Invalid email format", "status": false, "error": "INVALID_EMAIL_FORMAT" }`
- Invalid OTP: `{ "message": "Invalid or expired OTP", "status": false, "error": "INVALID_OTP" }`
- User exists: `{ "message": "User already exists and is verified. Please try login instead.", "status": false, "error": "USER_ALREADY_EXISTS" }`

#### POST `/users/login`
Login with email and password.
```json
{
  "email": "user@example.com",
  "password": "password123"
}
```
**Response:**
- Success: `{ "message": "Login successful", "status": true, "userId": 1, "token": "..." }`
- Invalid email: `{ "message": "Invalid email format", "status": false, "error": "INVALID_EMAIL_FORMAT" }`
- Invalid credentials: `{ "message": "Invalid email or password", "status": false, "error": "INVALID_CREDENTIALS" }`
- Account deactivated: `{ "message": "Account is deactivated. Please contact support.", "status": false, "error": "ACCOUNT_DEACTIVATED" }`
- Not verified: `{ "message": "User not verified. Please signup to verify your account.", "status": false, "error": "USER_NOT_VERIFIED" }`

#### POST `/users/logout`
Logout the current user.
```json
{
  "email": "user@example.com"
}
```
Response: `{ "message": "Logout successful", ... }`

#### POST `/users/forgotpassword`
Request OTP for password reset.
```json
{
  "email": "user@example.com"
}
```
Response: `{ "message": "OTP sent successfully you can check your email", ... }`

#### POST `/users/verify-otp`
Verify OTP for email.
```json
{
  "email": "user@example.com",
  "otp": "123456"
}
```
Response: `{ "message": "OTP verified successfully", ... }`

#### POST `/users/change-password`
Change password using email.
```json
{
  "email": "user@example.com",
  "password": "newpassword"
}
```
Response: `{ "message": "Password changed successfully", ... }`

#### POST `/users/social-login`
Login via social provider (Google/Facebook).
```json
{
  "email": "user@example.com"
}
```
Response: `{ "message": "Social login successful", ... }`

---

### Profile Management

#### PUT `/users/profile-picture`
Upload a profile picture.
Form-data: `file` (image file)
Response: `{ "success": true, "message": "Profile picture uploaded successfully" }`

#### GET `/users/profile-picture`
Get profile picture (base64).
Response:
```json
{
  "success": true,
  "has_photo": true,
  "photo_base64": "<base64 string>",
  "photo_mime_type": "image/png"
}
```

#### DELETE `/users/profile-picture`
Delete profile picture.
Response: `{ "success": true, "message": "Profile picture deleted successfully" }`

#### PUT `/users/phone-number`
Update phone number.
```json
{
  "phone_number": "+1234567890"
}
```
Response: `{ "success": true, "message": "Phone number updated successfully", ... }`

#### GET `/users/phone-number`
Get phone number.
Response: `{ "success": true, "phone_number": "+1234567890", "has_phone": true }`

#### DELETE `/users/phone-number`
Remove phone number.
Response: `{ "success": true, "message": "Phone number removed successfully" }`

#### GET `/users/me`
Get all user details, including connected Instagram/YouTube.
Response:
```json
{
  "success": true,
  "user": { ... },
  "youtube": { ... },
  "instagram": { ... }
}
```

---

### File Upload

#### POST `/users/upload`
Upload a file (image/pdf/txt).
Form-data: `file`
Response: `{ "message": "File uploaded successfully", "filename": "...", "path": "/uploads/..." }`

---

### YouTube Integration

#### GET `/connect-youtube`
Get OAuth URL for YouTube connection.
Response: `{ "auth_url": "...", "success": true }`

#### GET `/oauth2callback`
OAuth callback for YouTube.

#### GET `/youtube-status`
Check if YouTube is connected.
Response: `{ "connected": true, "channel_id": "...", "connected_at": "..." }`

#### DELETE `/disconnect-youtube`
Disconnect YouTube and remove channel data.
Response: `{ "success": true, "message": "...", "channel_id": "..." }`

#### POST `/youtube-data`
Fetch YouTube channel and video analytics.
```json
{
  "youtube_channel_id": "UCBJycsmduvYEL83R_U4JriQ",
  "video_limit": 50,
  "include_playlists": true
}
```
Response: `{ "success": true, ... }`

#### POST `/youtube-channel-id`
Extract channel ID from YouTube URL.
```json
{
  "youtube_url": "https://www.youtube.com/channel/UCBJycsmduvYEL83R_U4JriQ"
}
```
Response: `{ "success": true, "channel_id": "...", ... }`

#### GET `/youtube-analytics/{channel_id}`
Get stored analytics for a channel.
Response: `{ "success": true, "channel_id": "...", "data": { ... } }`

#### GET `/youtube-channels`
List all connected YouTube channels.
Response: `{ "success": true, "channel_count": 2, "channels": [ ... ] }`

---

### Instagram Integration

#### GET `/connect-instagram`
Get OAuth URL for Instagram business connection.
Response: `{ "auth_url": "...", "success": true }`

#### GET `/oauth2callback/instagram`
OAuth callback for Instagram.

#### DELETE `/disconnect-instagram`
Disconnect Instagram.
Response: `{ "success": true, "message": "Instagram credentials deleted" }`

#### POST `/instagram-data`
Fetch and store Instagram profile/media data.
```json
{
  "user_id": 1
}
```
Response: `{ "success": true, "profile_data": { ... }, "media_data": [ ... ] }`

---

### Brand Score & Analytics

#### POST `/brand-score`
Calculate brand score from Instagram/Youtube.
```json
{
  "instagram_username": "username",
  "youtube_channel_id": "UCBJycsmduvYEL83R_U4JriQ",
  "days": 30
}
```
Response: `{ "details": { ... }, "score": ..., "tier": ..., ... }`

#### POST `/comment-analyze`
Analyze YouTube channel comments.
```json
{
  "channel_id": "UCBJycsmduvYEL83R_U4JriQ"
}
```
Response: `{ "success": true, "analysis": { ... } }`

#### POST `/peak-time`
Get best posting times for YouTube.
```json
{
  "channel_id": "UCBJycsmduvYEL83R_U4JriQ"
}
```
Response: `{ "success": true, "analysis": { ... } }`

#### POST `/growth-suggestions`
Get growth suggestions for YouTube.
```json
{
  "channel_id": "UCBJycsmduvYEL83R_U4JriQ"
}
```
Response: `{ "success": true, "analysis": { ... } }`

#### POST `/youtube-carousel`
Get YouTube content carousel.
```json
{
  "channel_id": "UCBJycsmduvYEL83R_U4JriQ"
}
```
Response: `{ "success": true, "carousel": [ ... ], "summary": { ... } }`

#### POST `/instagram-carousel`
Get Instagram content carousel.
```json
{
  "username": "username"
}
```
Response: `{ "success": true, "carousel": [ ... ], "summary": { ... } }`

#### POST `/youtube-videos`
Get paginated YouTube videos.
```json
{
  "channel_id": "UCBJycsmduvYEL83R_U4JriQ",
  "Page_Number": 1,
  "Page_Size": 10
}
```
Response: `{ "success": true, "Videos": [ ... ] }`

#### POST `/instagram-videos`
Get paginated Instagram posts.
```json
{
  "username": "username",
  "Page_Number": 1,
  "Page_Size": 10
}
```
Response: `{ "success": true, "Videos": { ... } }`

#### POST `/hook-analyze`
Analyze content for hooks.
```json
{
  "content": "Your content here",
  "platform": "youtube"
}
```
Response: `{ ... }`

#### POST `/hook-appeal`
Analyze content appeal.
```json
{
  "content": "Your content here"
}
```
Response: `{ ... }`

#### POST `/modify-hook`
Modify content tone.
```json
{
  "content": "Your content here",
  "tone": "friendly"
}
```
Response: `{ "content": "Modified content..." }`

#### POST `/virality-predictor`
Predict content virality.
```json
{
  "content": "Your content here",
  "channel_id": "...",
  "username": "...",
  "followers": 1000,
  "category": "Education",
  "hashtags": ["#tag1", "#tag2"]
}
```
Response: `{ ... }`

#### POST `/image-analysis`
Analyze image virality.
Form-data: `image` (file), plus other fields.
Response: `{ ... }`

#### POST `/video-virality`
Analyze video virality.
Form-data: `video` (file), plus other fields.
Response: `{ ... }`

#### POST `/collaboration-suggestions`
Get collaboration suggestions for a category.
```json
{
  "channel_id": "UCBJycsmduvYEL83R_U4JriQ"
}
```
Response: `[ ... ]`

#### POST `/youtube/competitor-analysis`
Analyze YouTube competitors and get leaderboard, metrics, and recommendations.

**Request:**
```json
{
  "channel_id": "UCBJycsmduvYEL83R_U4JriQ",
  "competitors": [
    "UCzwCEE_PchiBULMnAJqhGVg",
    "UCjECA8ZHP52yFjKyRW4-8Hw"
    // ...up to 10 competitor channel IDs or names
  ],
  "start_date": "2024-05-01T00:00:00Z",
  "end_date": "2024-06-01T00:00:00Z"
}
```

**Response:**
```json
{
  "status": true,
  "analysis_period": {
    "start_date": "2024-05-01",
    "end_date": "2024-06-01",
    "days": 31
  },
  "leaderboard": [
    {
      "channel_id": "...",
      "channel_name": "...",
      "is_your_channel": true,
      "engagement_rate": 3.73,
      "posting_frequency": 3.11,
      "velocity_score": 673.97,
      "avg_views": 6065,
      "total_videos": 4,
      "content_distribution": { "video": 1, "short": 3 },
      "growth_score": 80.84,
      "subscriber_count": 12345,
      "composite_score": 85.23,
      "rank": 1
    }
    // ...other channels
  ],
  "recommendations": [
    "Diversify content mix to include more live sessions and tutorials.",
    "Maintain a regular posting schedule for better engagement.",
    "Experiment with new formats to increase reach.",
    "Engage with your audience through comments and live Q&A.",
    "Analyze top competitor's content for inspiration.",
    "Optimize video titles and thumbnails for higher CTR.",
    "Leverage trending topics in your niche."
  ],
  "message": "Competitor analysis completed successfully"
}
```

**Leaderboard Composite Score Calculation:**
- The leaderboard ranks channels using a composite score based on normalized metrics:
  - Engagement rate
  - Posting frequency
  - Velocity score (views per video per day)
  - Growth in engagement rate
  - Growth in velocity
  - **Subscriber count** (newly added)
- Each metric is normalized across all channels and weighted:
  ```
  composite_score = (
      engagement_rate_norm * 0.20 +
      posting_frequency_norm * 0.12 +
      velocity_score_norm * 0.18 +
      engagement_growth_norm * 0.12 +
      velocity_growth_norm * 0.13 +
      subscriber_count_norm * 0.25
  ) * 100
  ```
- Scores are scaled to 0–100 for easier comparison.

**Notes:**
- If a channel has no videos in the period, all metrics are zero.
- Recommendations are returned as clean actionable strings.

---

### Podcast Analytics

#### POST `/podcast-results`
Get podcast playlists and episodes.
```json
{
  "channel_id": "UCBJycsmduvYEL83R_U4JriQ"
}
```
Response: `{ "success": true, "data": { ... } }`

#### POST `/guest-performance`
Get guest performance analytics.
```json
{
  "guest_name": "Guest Name"
}
```
Response: `{ "success": true, "guest": "...", "performance": { ... } }`

---

### Short Link Management

#### POST `/shorten-link`
Create a short link.
```json
{
  "url": "https://example.com"
}
```
Response: `{ "short_url": "...", "link_id": "..." }`

#### GET `/link/{link_id}`
Redirect to original URL.

#### GET `/short-link/analytics/{link_id}`
Get analytics for a short link.
Response: `{ ... }`

#### GET `/analytics/all`
Get analytics for all short links for the user.
Response: `{ ... }`

#### GET `/short-link/user-stats`
Get user stats for short links.
Response: `{ ... }`

#### DELETE `/delete-link/{link_id}`
Delete a short link.
Response: `{ "success": true, "message": "Short link deleted successfully", ... }`


#### POST `/bugs/report`
Submit a bug report.

Request body (multipart/form-data):
- `title`: Bug title (string)
- `description`: Detailed bug description (string)
- `images`: (optional) One or more image files (field name: `images[]`)

Example using form-data:
```
title: "Bug title"
description: "Detailed bug description"
images[]: <file1.png>
images[]: <file2.jpg>
```

Response:
```json
{
  "success": true,
  "message": "Bug report submitted"
}
```

#### GET `/bugs/list`
Returns a list of bug reports submitted by the logged-in user.

**Request:**  
- Method: GET  
- Auth: Required (session or token)

**Response:**
```json
{
  "success": true,
  "bugs": [
    {
      "id": 1,
      "title": "Bug title",
      "description": "Bug description",
      "bug_status": "open",
      "created_at": "2024-06-01T12:34:56"
    }
    // ...more bugs...
  ]
}
```

---

### POST `/users/change-password-auth`
Change password for the currently logged-in user.

**Request:**  
- Method: POST  
- Auth: Required  
- Body:
```json
{
  "confirm_password": "confirm_password",
  "new_password": "new_password"
}
```

**Response:**
```json
{
  "success": true,
  "message": "Password changed successfully"
}
```

# BuildOS-AI API Documentation

## Admin APIs

### Authentication
- `POST /admin/login`  
  Admin login. Returns token and admin info.

- `POST /admin/logout`  
  Admin logout. Deletes admin session cookie.

### Profile
- `GET /admin/profile`  
  Get admin profile details.

- `POST /admin/change-password`  
  Change admin password.  
  Request: `{ new_password, confirm_password }`

### User Management
- `GET /admin/users/all?start_date=&end_date=&search=`  
  List all users with optional filters:  
  - `start_date`, `end_date`: Filter by user creation date  
  - `search`: Filter by name or email (partial match)  
  Returns paginated user list.

- `POST /admin/users/change-password`  
  Change password for any user.  
  Request: `{ user_id, new_password, confirm_password }`

- `POST /admin/users/update-status`  
  Activate or deactivate user account.  
  Request: `{ user_id, is_active }`  
  Response: `{ "success": true, "message": "User account activated/deactivated successfully" }`

- `GET /admin/users-details/{user_id}?start_date=&end_date=`  
  Get user details, connected Instagram/YouTube, and API usage analytics for a date range.

- `GET /admin/userdetails/{user_id}`  
  Get user details including account status and connected social accounts.  
  Response: `{ "success": true, "user": {...}, "is_active": true, "instagram_account": "...", "youtube_account": "..." }`

### Analytics
- `GET /admin/analytics/users?days=&limit=`  
  User-wise API usage analytics.

- `GET /admin/analytics/screens?start_date=&end_date=`  
  Cumulative screen usage analytics for all users in a date range.

### Bug Management
- `GET /admin/bugs/all?start_date=&end_date=`  
  List all bugs with optional date filters.  
  Returns bug info with user details.

- `POST /admin/bugs/update-status/{bug_id}`  
  Update bug status (`pending` or `resolved`).

- `DELETE /admin/bugs/delete/{bug_id}`  
  Delete a bug.

### Notification Management
- `GET /admin/notifications?limit=&offset=`  
  Get all notifications with pagination.  
  Request: `limit` (default: 50), `offset` (default: 0)  
  Response: `{ "success": true, "notifications": [...], "limit": 50, "offset": 0 }`

- `POST /admin/notifications`  
  Create a new notification.  
  Request: `{ title, description, email }`  
  Response: `{ "success": true, "message": "Notification created successfully", "notification_id": 1 }`

- `PUT /admin/notifications/{notification_id}/read`  
  Mark a notification as read.  
  Response: `{ "success": true, "message": "Notification marked as read" }`

- `DELETE /admin/notifications/{notification_id}`  
  Delete a notification.  
  Response: `{ "success": true, "message": "Notification deleted successfully" }`

### Real-time Features
- `WebSocket /admin/ws/notifications`  
  WebSocket connection for real-time admin notifications.  
  Broadcasts messages when users register or perform important actions.

## User APIs

- `POST /users/login`  
  User login.

- `GET /userdetails/{user_id}`  
  Get user's connected Instagram and YouTube accounts.

---

**Note:**  
- All admin APIs require authentication via the `Authorization` header with a valid admin token.
- User registration automatically creates a notification for admins.
- Notifications are stored in the database with fields: title, description, email, is_read, created_at, updated_at.
- Real-time notifications are sent via WebSocket to connected admin clients.

## API Usage Logging

- API usage is logged only for endpoints where `log: None = Depends(log_api_usage)` is added.
- You can manually log a screen open event from the frontend using:

  ```
  POST /log-screen
  {
    "screen": "Dashboard"
  }
  ```

- The `/log-screen` endpoint will log the provided screen name for the current user.


### User Notification Endpoints

#### Get User Notifications
```http
GET /user/notifications/{user_id}?limit=20&offset=0
```

**Parameters:**
- `user_id`: User ID (path parameter)
- `limit`: Number of notifications to fetch (default: 20)
- `offset`: Pagination offset (default: 0)

**Headers:**
```
Authorization: Bearer <token>
```

**Response:**
```json
{
  "success": true,
  "notifications": [
    {
      "id": 1,
      "title": "Welcome to BuildOS AI",
      "message": "Your account has been successfully created",
      "type": "success",
      "is_read": false,
      "created_at": "2024-01-15T10:30:00Z"
    }
  ]
}
```

#### Mark Single Notification as Read
```http
POST /user/notifications/mark-read
```

**Request Body:**
```json
{
  "notification_id": 1
}
```

**Headers:**
```
Authorization: Bearer <token>
Content-Type: application/json
```

**Response:**
```json
{
  "success": true,
  "message": "Notification marked as read"
}
```

#### Mark All Notifications as Read
```http
PUT /user/notifications/mark-all-read
```

**Headers:**
```
Authorization: Bearer <token>
```

**Response:**
```json
{
  "success": true,
  "message": "All notifications marked as read"
}
```

## Admin Analytics Endpoints

- `/admin/users-details/{user_id}` and `/admin/analytics/screens` always return all possible screens:
  - Dashboard
  - Hook & Content Analyzer
  - Virality Predictor
  - Engagement Heatmap
  - Influence Network Map
  - Podcast Analytics
  - Competitor Scorecard
  - Link Tracker

- If analytics for any screen is not present, its count will be returned as `0`.
