from pydantic import BaseModel, EmailStr
from typing import Optional,List

class UserSignup(BaseModel):
    name: str
    email: EmailStr
    password: str
    otp: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class ForgotPassword(BaseModel):
    email: EmailStr

class SocialLogin(BaseModel):
    email: EmailStr

class VerifyOTP(BaseModel):
    email: EmailStr
    otp: str

class ChangePassword(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    message: str
    status: bool
    userId: Optional[int] = None
    token: Optional[str] = None
    otp: Optional[str] = None
    users: Optional[list] = None
    
class BrandScoreRequest(BaseModel):
    instagram_username: str
    youtube_channel_id: str
    platforms: list[str]

class YouTubeRequest(BaseModel):
    youtube_channel_id: str
    video_limit: Optional[int] = None
    include_playlists: bool = True
    force_refresh: bool = False

class YouTubeURLRequest(BaseModel):
    youtube_url: str
    
class CommentAnalysisRequest(BaseModel):
    channel_id:str
    
class HashtagRecommendations(BaseModel):
    channel_id:str
    title:str    
    
class GrowthSuggestion(BaseModel):
    channel_id:str
    
class PeakTime(BaseModel):
    channel_id:str
    
class ContentSuggestions(BaseModel):
    content:str
    channel_id:str  
    followers:str
    category:str
    hashtags: Optional[List[str]] = None
    region_code: str = "IN"
    max_results: int = 20
    
class YoutubeVideoRequest(BaseModel):
    channel_id: str
    Page_Number: int = 1
    Page_Size: int = 10

class ContentInput(BaseModel):
    content: str
    
class ContentAppeal(BaseModel):
    content: str

class ModifyContent(BaseModel):
    content:str
    tone:str

class ContentVirality(BaseModel):
    content: str
    channel_id: str
    target_platform: str
    target_audience: str
    hashtags: List[str]
    region_code: str = "IN"
    max_results: int = 10

