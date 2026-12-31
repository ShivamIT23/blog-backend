from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field
from pydantic.networks import EmailStr
from app.utils import DEFAULT_AVATAR_URL

AccountType = Literal["individual", "organization", "author"]
ApprovalStatus = Literal["none", "pending", "approved", "rejected"]
AdSenseStatus = Literal["none", "pending", "approved", "rejected"]
DomainPlan = Literal["free_subdomain", "custom_subdomain", "custom_domain"]
DomainStatus = Literal["active", "pending_purchase", "pending_dns"]
TrackEventType = Literal["view", "click", "redirect"]
PostType = Literal["article", "daily", "newsletter"]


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
    username: Optional[str] = Field(default=None, min_length=3, max_length=30)
    bio: Optional[str] = Field(default=None, max_length=300)
    websiteUrl: Optional[str] = Field(default=None, max_length=300)
    companyName: Optional[str] = Field(default=None, max_length=120)


class DomainUpdateIn(BaseModel):
    subdomain: Optional[str] = Field(default=None, min_length=3, max_length=30)
    domainPlan: Optional[DomainPlan] = None
    customDomain: Optional[str] = Field(default=None, max_length=120)


class AdSenseReviewIn(BaseModel):
    action: Literal["approve", "reject"]
    adRpm: Optional[float] = Field(default=None, ge=0, le=100)
    publisherId: Optional[str] = Field(default=None, max_length=80)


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
    # Monetization (Google AdSense)
    adsenseStatus: AdSenseStatus = "none"
    adsenseAppliedAt: Optional[datetime] = None
    adsensePublisherId: Optional[str] = None
    adRpm: float = 2.5
    # Blog domain / subdomain
    subdomain: str = ""
    domainPlan: DomainPlan = "free_subdomain"
    customDomain: Optional[str] = None
    domainStatus: DomainStatus = "active"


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
    postType: PostType = Field(default="article")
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
    dislikes: int = 0
    whoDisliked: List[str] = Field(default_factory=list)
    commentCount: int = 0


class CommentCreate(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)


class CommentOut(BaseModel):
    id: str
    post_id: str
    owner_id: str
    owner_name: str
    owner_username: str = ""
    owner_photo: Optional[str] = DEFAULT_AVATAR_URL
    text: str
    date: datetime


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
    adsenseStatus: AdSenseStatus = "none"
    adRpm: float = 2.5
    estimatedEarnings: float = 0.0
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
    subdomain: str = ""
    customDomain: Optional[str] = None
    postCount: int = 0
    posts: List[PostWithUser] = Field(default_factory=list)


# Alias for backward compatibility
Post = PostWithUser


# ---------------------------------------------------------------------------
# Books / Novels / Serialized Stories (GoodNovel-style, 15% platform fee)
# ---------------------------------------------------------------------------

BookPricing = Literal["free", "paid"]
BookStatus = Literal["ongoing", "completed"]


class BookCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    description: str = Field(..., min_length=1, max_length=2000)
    genre: str = Field(default="Fiction", min_length=1, max_length=50)
    coverImage: Optional[str] = Field(default=None, max_length=500)
    pricing: BookPricing = Field(default="free")
    price: float = Field(default=0.0, ge=0.0, le=999.0)
    status: BookStatus = Field(default="ongoing")


class BookUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=180)
    description: Optional[str] = Field(default=None, min_length=1, max_length=2000)
    genre: Optional[str] = Field(default=None, min_length=1, max_length=50)
    coverImage: Optional[str] = Field(default=None, max_length=500)
    pricing: Optional[BookPricing] = None
    price: Optional[float] = Field(default=None, ge=0.0, le=999.0)
    status: Optional[BookStatus] = None


class ChapterCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    content: str = Field(..., min_length=1)
    order: Optional[int] = Field(default=None, ge=1)
    isFreePreview: bool = Field(default=False)
    publishAt: Optional[datetime] = None


class ChapterUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=180)
    content: Optional[str] = Field(default=None, min_length=1)
    order: Optional[int] = Field(default=None, ge=1)
    isFreePreview: Optional[bool] = None
    publishAt: Optional[datetime] = None


class ChapterOut(BaseModel):
    id: str
    book_id: str
    title: str
    order: int
    isFreePreview: bool = False
    publishAt: Optional[datetime] = None
    isPublished: bool = True
    isScheduled: bool = False
    isLocked: bool = False
    content: Optional[str] = None
    wordCount: int = 0
    readTime: str = "1 min read"
    createdAt: datetime


class BookOut(BaseModel):
    id: str
    title: str
    slug: str
    description: str
    genre: str
    coverImage: Optional[str] = None
    pricing: BookPricing = "free"
    price: float = 0.0
    status: BookStatus = "ongoing"
    owner_id: str
    owner_name: str
    owner_username: str = ""
    owner_photo: Optional[str] = DEFAULT_AVATAR_URL
    chapterCount: int = 0
    publishedChapterCount: int = 0
    salesCount: int = 0
    unlocked: bool = False
    isOwner: bool = False
    createdAt: datetime
    # Owner-only revenue breakdown (15% platform fee, 85% author earnings)
    grossRevenue: Optional[float] = None
    platformFee: Optional[float] = None
    authorEarnings: Optional[float] = None


class BookDetailOut(BookOut):
    chapters: List[ChapterOut] = Field(default_factory=list)


class BookEarningsSummary(BaseModel):
    totalBooks: int = 0
    totalSales: int = 0
    grossRevenue: float = 0.0
    platformFeeRate: float = 0.15
    platformFee: float = 0.0
    netAuthorEarnings: float = 0.0


# ---------------------------------------------------------------------------
# Reusable Subscribers (books waitlist, newsletter, future topics)
# ---------------------------------------------------------------------------

class SubscriberCreate(BaseModel):
    email: EmailStr
    subscribed_for: str = Field(default="books", min_length=2, max_length=50)


class SubscriberOut(BaseModel):
    id: str
    email: EmailStr
    subscribed_for: str
    alreadySubscribed: bool = False
    createdAt: datetime


# ---------------------------------------------------------------------------
# Dynamic Pricing Plans (editable from Admin Console)
# ---------------------------------------------------------------------------

class PlanBase(BaseModel):
    slug: str = Field(..., min_length=2, max_length=60)
    name: str = Field(..., min_length=1, max_length=100)
    price: float = Field(default=0.0, ge=0.0, le=999999.0)
    currency: str = Field(default="INR", min_length=3, max_length=6)
    currencySymbol: str = Field(default="₹", min_length=1, max_length=5)
    period: str = Field(default="/mo", max_length=20)
    description: str = Field(default="", max_length=300)
    features: List[str] = Field(default_factory=list)
    ctaLabel: str = Field(default="Get started", min_length=1, max_length=60)
    ctaLink: str = Field(default="/register", min_length=1, max_length=200)
    highlighted: bool = Field(default=False)
    active: bool = Field(default=True)
    order: int = Field(default=0, ge=0, le=1000)


class PlanCreate(PlanBase):
    pass


class PlanUpdate(BaseModel):
    slug: Optional[str] = Field(default=None, min_length=2, max_length=60)
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    price: Optional[float] = Field(default=None, ge=0.0, le=999999.0)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=6)
    currencySymbol: Optional[str] = Field(default=None, min_length=1, max_length=5)
    period: Optional[str] = Field(default=None, max_length=20)
    description: Optional[str] = Field(default=None, max_length=300)
    features: Optional[List[str]] = None
    ctaLabel: Optional[str] = Field(default=None, min_length=1, max_length=60)
    ctaLink: Optional[str] = Field(default=None, min_length=1, max_length=200)
    highlighted: Optional[bool] = None
    active: Optional[bool] = None
    order: Optional[int] = Field(default=None, ge=0, le=1000)


class PlanOut(PlanBase):
    id: str
    updatedAt: Optional[datetime] = None
