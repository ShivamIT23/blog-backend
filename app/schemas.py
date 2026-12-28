from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field
from pydantic.networks import EmailStr
from app.utils import DEFAULT_AVATAR_URL

AccountType = Literal["individual", "organization"]
ApprovalStatus = Literal["none", "pending", "approved", "rejected"]
TrackEventType = Literal["view", "click", "redirect"]


class User(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)


class UserCreate(User):
    fullName: str = Field(..., min_length=2, max_length=100)
    username: str = Field(..., min_length=3, max_length=30)
    photo: Optional[str] = Field(default=DEFAULT_AVATAR_URL)
    accountType: AccountType = Field(default="individual")
    websiteUrl: Optional[str] = Field(default=None, max_length=300)
    bio: Optional[str] = Field(default=None, max_length=300)
    companyName: Optional[str] = Field(default=None, max_length=120)
    applicationNote: Optional[str] = Field(default=None, max_length=500)


class UserUpdate(BaseModel):
    fullName: Optional[str] = Field(default=None, min_length=2, max_length=100)
    bio: Optional[str] = Field(default=None, max_length=300)
    websiteUrl: Optional[str] = Field(default=None, max_length=300)
    companyName: Optional[str] = Field(default=None, max_length=120)


class CompanyApplicationIn(BaseModel):
    companyName: str = Field(..., min_length=2, max_length=120)
    websiteUrl: Optional[str] = Field(default=None, max_length=300)
    note: Optional[str] = Field(default=None, max_length=500)


class AdminReviewIn(BaseModel):
    action: Literal["approve", "reject"]


class UserOut(BaseModel):
    id: str
    email: EmailStr
    username: str = ""
    name: str = ""
    photo: Optional[str] = Field(default=DEFAULT_AVATAR_URL)
    accountType: AccountType = "individual"
    dailyLimit: int = 1
    dailyPostsUsed: int = 0
    dailyApprovalStatus: ApprovalStatus = "none"
    websiteUrl: Optional[str] = None
    bio: Optional[str] = None
    companyName: Optional[str] = None
    isAdmin: bool = False
    hasApiKey: bool = False
    apiKeyPrefix: Optional[str] = None


class UserInfo(BaseModel):
    """Public user info — intentionally omits email for privacy."""
    id: str
    username: str = ""
    name: str
    photo: Optional[str] = Field(default=DEFAULT_AVATAR_URL)
    accountType: AccountType = "individual"
    websiteUrl: Optional[str] = None
    bio: Optional[str] = None
    companyName: Optional[str] = None


class PhotoChangeOut(BaseModel):
    result: Literal["success", "error", "limit_reached", "invalid_file"]
    other: Optional[UserOut] = None
    success: bool


class Token(BaseModel):
    access_token: str
    token_type: str
    user_photo: str
    user_id: str
    username: str = ""
    accountType: AccountType = "individual"
    dailyLimit: int = 1
    dailyApprovalStatus: ApprovalStatus = "none"
    isAdmin: bool = False


class ApiKeyOut(BaseModel):
    api_key: str
    prefix: str
    message: str


class PostBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    category: str = Field(..., min_length=1, max_length=50)
    mainImage: Optional[str] = None
    content: str = Field(..., min_length=1)
    summary: Optional[str] = Field(default="", max_length=300)
    externalUrl: Optional[str] = Field(default=None, max_length=500)
    canonicalUrl: Optional[str] = Field(default=None, max_length=500)
    tags: Optional[List[str]] = Field(default_factory=list)


class PostCreate(PostBase):
    pass


class PostResponse(PostBase):
    id: str
    slug: Optional[str] = None
    date: datetime
    owner_id: str
    readTime: str
    summary: str
    likes: int = 0
    whoLiked: List[str] = Field(default_factory=list)


class PostWithUser(PostResponse):
    owner_name: str
    owner_username: str = ""
    owner_photo: Optional[str] = Field(default=DEFAULT_AVATAR_URL)
    owner_website: Optional[str] = None
    owner_account_type: AccountType = "individual"


class PostWithAnalytics(PostWithUser):
    """Owner-only post representation including private analytics."""
    views: int = 0
    clicks: int = 0
    redirects: int = 0


class PostTrackIn(BaseModel):
    event: TrackEventType


class PostAnalyticsRow(BaseModel):
    id: str
    title: str
    slug: Optional[str] = None
    views: int = 0
    clicks: int = 0
    redirects: int = 0
    likes: int = 0
    date: datetime


class AnalyticsSummary(BaseModel):
    totalViews: int = 0
    totalClicks: int = 0
    totalRedirects: int = 0
    totalLikes: int = 0
    totalPosts: int = 0
    dailyPostsUsed: int = 0
    dailyLimit: int = 1
    posts: List[PostAnalyticsRow] = Field(default_factory=list)


class PublicUserProfile(BaseModel):
    """Public portfolio profile — no email and no private analytics."""
    id: str
    username: str
    name: str
    photo: Optional[str] = DEFAULT_AVATAR_URL
    accountType: AccountType = "individual"
    websiteUrl: Optional[str] = None
    bio: Optional[str] = None
    companyName: Optional[str] = None
    postCount: int = 0
    posts: List[PostWithUser] = Field(default_factory=list)


# Alias for backward compatibility
Post = PostWithUser
