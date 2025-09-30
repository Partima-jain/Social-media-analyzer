from pydantic import BaseModel, EmailStr
from typing import Optional,List,Any
from fastapi import Form
import json

class UserSignup(BaseModel):
    name: str
    email: EmailStr
    password: str
    otp: str
    phone_number: Optional[str] = None
    profile_photo: Optional[str] = None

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
    days: Optional[int] = 30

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

class YoutubeVideoRequest(BaseModel):
    channel_id: str
    Page_Number: int = 1
    Page_Size: int = 10

class ContentInput(BaseModel):
    content: str
    platform: str

class ContentAppeal(BaseModel):
    content: str

class ModifyContent(BaseModel):
    content:str
    tone:str
    
class ContentVirality(BaseModel):
    username: Optional[str] = None
    content: str
    channel_id: Optional[str] = None
    followers: str
    category: str
    hashtags: Optional[List[str]] = None
    region_code: str = "IN"
    max_results: int = 20
    
class ContentSuggestions(BaseModel):
     content:str

class VideoViralityRequest(BaseModel):
    username: Optional[str] = None
    content: str
    channel_id: Optional[str] = None
    followers: Optional[str] = None
    category: str
    hashtags: Optional[List[str]] = None
    region_code: str = "IN"
    max_results: int = 20
    script: str

    @classmethod
    def as_form(
        cls,
        username: Optional[str] = Form(None),
        content: str = Form(...),
        channel_id: Optional[str] = Form(None),
        followers: str = Form(""),
        category: str = Form(...),
        hashtags: Optional[str] = Form(None),
        region_code: str = Form("IN"),
        max_results: int = Form(20),
        script: str = Form(...)
    ):
        parsed_hashtags = None
        if hashtags:
            if isinstance(hashtags, list):
                tags = hashtags
            else:
                tags = hashtags.split(",")
            parsed_hashtags = [t.strip() for t in tags if t.strip()]
        return cls(
            username=username,
            content=content,
            channel_id=channel_id,
            followers=followers,
            category=category,
            hashtags=parsed_hashtags,
            region_code=region_code,
            max_results=max_results,
            script=script
        )
     
class ImageAnalysisRequest(BaseModel):
    username: Optional[str] = None
    content: str
    channel_id: Optional[str] = None
    followers: str = ""
    category: str = ""
    hashtags: Optional[str] = None
    region_code: str = "IN"
    max_results: int = 20
    
    @classmethod
    def as_form(
        cls,
        username: Optional[str] = Form(None),
        content: str = Form(...),
        channel_id: Optional[str] = Form(None),
        followers: str = Form(""),
        category: str = Form(""),
        hashtags: Optional[str] = Form(None),
        region_code: str = Form("IN"),
        max_results: int = Form(20)
    ):
        parsed_hashtags = None
        if hashtags:
            if isinstance(hashtags, list):
                tags = hashtags
            else:
                tags = hashtags.split(",")

        return cls(
            username=username,
            content=content,
            channel_id=channel_id,
            followers=followers,
            category=category,
            hashtags=parsed_hashtags,
            region_code=region_code,
            max_results=max_results
        )


class GuestRequest(BaseModel):
    guest_name: str
    niche: str

class InstagramDataRequest(BaseModel):
    user_id: Optional[int] = None
    username: Optional[str] = None

class PeakTimeInstagram(BaseModel):
    username: Optional[str] = None

class CompetitorAnalysisRequest(BaseModel):
    channel_id: str
    competitors: List[str]
    duration: Optional[int] = 14
    month: Optional[int] = None
    year: Optional[int] = None
    
class CompetitorDataIn(BaseModel):
    channel_id: str
    competitors: Any

class UpdatePhoneNumber(BaseModel):
    phone_number: str

class BugReport(BaseModel):
    title: str
    description: str

class ChangePasswordAuthRequest(BaseModel):
    new_password: str
    confirm_password: str
