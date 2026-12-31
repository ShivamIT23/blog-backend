"""
Seed script to insert 50 realistic blog posts (and 5 demo authors) into MongoDB.

Usage (from T:\\Angular-Projects\\blog-backend):
    python seed_blogs.py
"""

import asyncio
from datetime import datetime, timedelta, timezone
from bson import ObjectId

from app.database import db, ensure_indexes
from app.routes.posts import CATEGORY_MAP
from app.utils import DEFAULT_AVATAR_URL, calculate_read_time, hash_password, slugify

SEED_AUTHORS = [
    {
        "name": "Rhea Sharma",
        "username": "rheasharma",
        "email": "rhea.seed@paidpen.dev",
        "bio": "Freelance writer covering technology, design, and independent publishing.",
        "websiteUrl": "https://paidpen.shivam-gupta.in",
        "companyName": "PaidPen Editorial",
        "accountType": "organization",
        "dailyLimit": 3,
        "dailyApprovalStatus": "approved",
        "adsenseStatus": "approved",
        "adRpm": 3.2,
    },
    {
        "name": "Aditya Joshi",
        "username": "adityajoshi",
        "email": "aditya.seed@paidpen.dev",
        "bio": "Backend engineer writing practical notes on APIs, databases, and cloud infrastructure.",
        "websiteUrl": "https://opnixlabs.com",
        "companyName": "OpnixLabs",
        "accountType": "organization",
        "dailyLimit": 3,
        "dailyApprovalStatus": "approved",
        "adsenseStatus": "approved",
        "adRpm": 2.8,
    },
    {
        "name": "Ananya Verma",
        "username": "ananyaverma",
        "email": "ananya.seed@paidpen.dev",
        "bio": "Product builder, runner, and weekend home cook.",
        "websiteUrl": "https://opnixlabs.in",
        "companyName": None,
        "accountType": "individual",
        "dailyLimit": 1,
        "dailyApprovalStatus": "none",
        "adsenseStatus": "pending",
        "adRpm": 2.5,
    },
    {
        "name": "Kabir Mehta",
        "username": "kabirmehta",
        "email": "kabir.seed@paidpen.dev",
        "bio": "Personal finance enthusiast and startup operator.",
        "websiteUrl": None,
        "companyName": None,
        "accountType": "individual",
        "dailyLimit": 1,
        "dailyApprovalStatus": "none",
        "adsenseStatus": "none",
        "adRpm": 2.5,
    },
    {
        "name": "Mira Nair",
        "username": "miranair",
        "email": "mira.seed@paidpen.dev",
        "bio": "Travel photographer, sustainability writer, and lifelong learner.",
        "websiteUrl": None,
        "companyName": None,
        "accountType": "individual",
        "dailyLimit": 1,
        "dailyApprovalStatus": "none",
        "adsenseStatus": "none",
        "adRpm": 2.5,
    },
]

# 50 curated blog entries: (title, category, summary, tags, likes, views)
SEED_POSTS = [
    ("How Modern Bloggers Are Moving Back to Fast Static-Style Readers", "Technology", "Why lightweight typography and clean layouts beat bloated CMS plugins for reader retention.", ["blogging", "web", "performance"], 64, 1840),
    ("Designing a News-First Homepage That Keeps Readers Scrolling", "Technology", "Practical editorial grid patterns borrowed from top digital publications.", ["design", "ux", "media"], 51, 1320),
    ("Practical Angular 19 Tips for Snappier Route Transitions", "Technology", "Standalone components, lazy loading, and smart scrolling settings that improve UX.", ["angular", "frontend", "typescript"], 78, 2410),
    ("FastAPI + MongoDB Indexes: The Small Change That Cut Latency 10x", "Technology", "Adding sparse unique indexes and sort indexes before traffic arrives.", ["fastapi", "mongodb", "backend"], 49, 1590),
    ("Building Reliable Custom Subdomain Routing for Creator Platforms", "Technology", "How wildcard DNS and reverse proxies power name.platform.com blogs.", ["dns", "devops", "saas"], 42, 1180),
    ("Why Simple API Keys Still Beat Complex OAuth for Solo Developers", "Technology", "Scoping, hashing, and rotating developer keys for automated publishing workflows.", ["security", "api", "developers"], 37, 940),
    ("Clean CSS Variables: Maintaining Light and Dark Themes Effortlessly", "Technology", "One semantic token palette that scales across every page and component.", ["css", "dark-mode", "ui"], 55, 1670),
    ("How to Turn a Weekend Blog Into a Steady Side Income", "Business", "Realistic milestones for traffic, newsletters, and Google AdSense monetization.", ["monetization", "adsense", "startups"], 83, 2890),
    ("Bootstrapping a Content Product Without Venture Funding", "Business", "Keeping hosting costs low while focusing on organic search and writer loyalty.", ["bootstrapping", "saas", "business"], 44, 1210),
    ("The Anatomy of a High-Converting Author Portfolio Page", "Business", "What readers and sponsors actually look for when landing on your profile.", ["portfolio", "branding", "growth"], 31, 880),
    ("SEO Basics That Still Matter for Independent Publishers in 2026", "Business", "Clean slugs, canonical URLs, internal links, and genuinely useful answers.", ["seo", "content", "marketing"], 69, 2150),
    ("Pricing Creator Tools Simply So People Actually Understand Them", "Business", "Why two clear tiers convert better than a confusing matrix of add-ons.", ["pricing", "product", "strategy"], 28, 760),
    ("Partnering With Small Brands for Direct Blog Sponsorships", "Business", "How niche newsletters and blogs land recurring sponsors without huge traffic.", ["sponsorships", "revenue", "creators"], 35, 920),
    ("10-Minute Morning Mobility Routine for Desk Workers", "Health", "Undo hours of sitting with five simple movements before opening your laptop.", ["mobility", "health", "habits"], 58, 1740),
    ("Better Sleep Hygiene When You Work Across Time Zones", "Health", "Light exposure, screen cutoffs, and caffeine timing that actually stick.", ["sleep", "wellness", "remote"], 41, 1130),
    ("Managing Eye Strain During Long Writing and Coding Sessions", "Health", "Contrast ratios, font sizing, and the 20-20-20 rule explained simply.", ["eyes", "ergonomics", "health"], 33, 980),
    ("Why Daily Walking Still Outperforms Most Complicated Routines", "Health", "Low-friction cardio that boosts focus, mood, and creative thinking.", ["walking", "fitness", "mindset"], 62, 1950),
    ("Building a Quiet Digital Workspace That Protects Your Focus", "Lifestyle", "Trimming notifications, tabs, and feed clutter so deep work feels natural.", ["focus", "minimalism", "lifestyle"], 47, 1340),
    ("The Joy of Keeping a Weekly Public Notebook", "Lifestyle", "Writing short honest logs builds clarity and connects you with sharp readers.", ["writing", "journaling", "habits"], 53, 1510),
    ("How to Reset a Messy Desk in Under Five Minutes", "Lifestyle", "A three-zone desktop rule that keeps essentials handy and distractions gone.", ["workspace", "organization", "lifestyle"], 26, 710),
    ("Why Small Analog Rituals Make Digital Work More Sustainable", "Lifestyle", "Coffee walks, paper checklists, and hard stop times after work.", ["balance", "remote", "routines"], 39, 1020),
    ("What Amateur Athletes Can Learn From Pro Recovery Schedules", "Sports", "Deload weeks, hydration, and pacing strategies that prevent burnout.", ["sports", "recovery", "training"], 34, 890),
    ("How Data Analytics Quietly Transformed Modern Football Tactics", "Sports", "Expected goals, pressing traps, and why possession isn't everything.", ["football", "analytics", "sports"], 71, 2240),
    ("The Rise of Community Running Clubs in Every Major City", "Sports", "Why casual 5K groups became the new favorite weekend social spot.", ["running", "community", "sports"], 48, 1420),
    ("Cricket Pitch Reading: A Beginner's Guide to Surface Conditions", "Sports", "Cracks, grass cover, and moisture explained for everyday fans.", ["cricket", "strategy", "sports"], 45, 1360),
    ("Learning in Public: How Writing Explanations Accelerates Mastery", "Education", "Teaching a concept to beginners reveals gaps in your own understanding fast.", ["learning", "writing", "education"], 67, 2090),
    ("Building a Personal Study Roadmap Without Tutorial Hell", "Education", "Pairing one core resource with small weekly shipped projects.", ["study", "coding", "education"], 59, 1810),
    ("Spaced Repetition Made Simple for Busy Professionals", "Education", "Retaining technical concepts, languages, and books in ten minutes a day.", ["memory", "productivity", "education"], 38, 1060),
    ("How to Read Non-Fiction Books Without Forgetting Everything", "Education", "Margin notes, chapter summaries, and turning highlights into blog posts.", ["reading", "books", "notes"], 46, 1290),
    ("Five Weeknight One-Pan Meals That Take Under 25 Minutes", "Food", "Minimal dishes, bold pantry flavors, and reliable leftovers for lunch.", ["cooking", "recipes", "food"], 74, 2380),
    ("Mastering Homemade Masala Chai From Whole Spices", "Food", "Grinding cardamom, ginger, and peppercorns for balanced café-level flavor.", ["chai", "indian-food", "drinks"], 81, 2670),
    ("Sourdough Starter Troubleshooting for First-Time Bakers", "Food", "Fixing sluggish rises, overly sour loaves, and sticky dough.", ["baking", "sourdough", "food"], 36, 970),
    ("How to Stock a Budget-Friendly Kitchen Pantry", "Food", "Twelve versatile staples that make spontaneous cooking effortless.", ["pantry", "budget", "cooking"], 29, 810),
    ("Why Indie Films Are Winning Back Tired Streaming Audiences", "Entertainment", "Tighter scripts, distinct voices, and memorable ninety-minute stories.", ["movies", "indie", "entertainment"], 52, 1480),
    ("Best Cozy Soundtracks for Deep Writing Sessions", "Entertainment", "Instrumental albums and ambient scores that never break your flow.", ["music", "playlists", "focus"], 43, 1230),
    ("The Comeback of Short Limited Series Over Endless Seasons", "Entertainment", "Why six crisp episodes often leave a bigger mark than sixty.", ["tv", "streaming", "culture"], 40, 1140),
    ("48 Hours in Jaipur: Markets, Forts, and Quiet Morning Cafés", "Travel", "A paced weekend itinerary that skips the rushed checklist traps.", ["jaipur", "india", "travel"], 68, 2110),
    ("Packing Carry-On Only for a Two-Week Workation", "Travel", "Layering clothes, cable kits, and picking bags that fit every cabin.", ["packing", "nomad", "travel"], 54, 1590),
    ("How to Find Great Local Food Away From Tourist Strips", "Travel", "Simple observation tricks that beat five-star sponsored listings.", ["travel", "food", "tips"], 49, 1430),
    ("Train Travel vs Short Flights: Why Rails Are Worth the Extra Hour", "Travel", "City-center arrivals, legroom, and getting real reading time done.", ["trains", "travel", "slow-travel"], 32, 870),
    ("Emergency Funds Explained Without Scary Jargon", "Finance", "How many months to save, where to park it, and when to actually use it.", ["savings", "finance", "money"], 61, 1890),
    ("Understanding RPM vs CPM for New Google AdSense Publishers", "Finance", "The key metrics that determine how much your blog earns per 1,000 views.", ["adsense", "rpm", "finance"], 86, 3120),
    ("Simple Monthly Budgeting Using Just Three Buckets", "Finance", "Fixed bills, future goals, and guilt-free spending without spreadsheets.", ["budgeting", "finance", "habits"], 50, 1460),
    ("Tracking Freelance Income and Taxes From Day One", "Finance", "Separating accounts and saving a flat percentage every time you get paid.", ["freelance", "taxes", "finance"], 44, 1240),
    ("Strength Training Twice a Week: Surprisingly Effective Basics", "Fitness", "Four compound movements that build real strength on a tight schedule.", ["strength", "fitness", "workout"], 57, 1690),
    ("How to Stay Consistent With Exercise During Busy Launch Weeks", "Fitness", "Lowering the minimum bar to fifteen minutes keeps the habit alive.", ["consistency", "fitness", "habits"], 38, 1080),
    ("Simple Home Energy Tweaks That Lower Monthly Bills", "Environment", "LED swaps, draft sealing, and smart scheduling for quieter savings.", ["energy", "sustainability", "home"], 30, 840),
    ("Repairing Electronics Before Replacing Them: A Practical Guide", "Environment", "Batteries, cables, and local repair shops that extend gadget life.", ["repair", "tech", "environment"], 42, 1190),
    ("Why Honest Release Notes Build Trust Faster Than Hype", "General", "Clear changelogs turn casual visitors into loyal long-term readers.", ["writing", "product", "general"], 35, 960),
    ("A Creator's Checklist Before Hitting Publish on Any Post", "General", "Headlines, summaries, cover images, tags, and checking mobile readability.", ["publishing", "checklist", "blogging"], 63, 1980),
]


def _build_article_html(title: str, summary: str, category: str) -> str:
    return (
        f"<p><strong>{summary}</strong></p>"
        f"<p>When writing about <em>{category.lower()}</em>, clarity matters more than length. "
        f"Readers land on your article looking for an immediate takeaway they can actually apply.</p>"
        f"<h2>Key Takeaways</h2>"
        f"<ul>"
        f"<li>Start with the core problem your reader wants to solve today.</li>"
        f"<li>Break long walls of text into short, scannable sections and practical examples.</li>"
        f"<li>Add a concise summary and relevant tags so search engines and new readers discover your work.</li>"
        f"</ul>"
        f"<blockquote>Good writing respects the reader's time and leaves them with one clear idea to remember.</blockquote>"
        f"<h2>Putting It Into Practice</h2>"
        f"<p>Pick one small adjustment from <strong>{title}</strong> and test it this week. "
        f"Measure what works, note what didn't, and publish your follow-up so others in the community can learn from your experience.</p>"
    )


async def seed() -> None:
    await ensure_indexes()
    now = datetime.now(timezone.utc)
    default_pw = hash_password("PaidPen@123")

    author_docs = []
    for author in SEED_AUTHORS:
        existing = await db.users.find_one({"email": author["email"]})
        if existing:
            author_docs.append(existing)
            continue

        doc = {
            **author,
            "password": default_pw,
            "postCount": 0,
            "changePerMonth": 0,
            "lastPhotoChangeMonth": now.strftime("%Y-%m"),
            "photo": DEFAULT_AVATAR_URL,
            "subdomain": author["username"],
            "domainPlan": "free_subdomain",
            "domainStatus": "active",
            "isAdmin": False,
            "createdAt": now - timedelta(days=90),
        }
        res = await db.users.insert_one(doc)
        doc["_id"] = res.inserted_id
        author_docs.append(doc)

    inserted = 0
    skipped = 0
    for idx, (title, category, summary, tags, likes, views) in enumerate(SEED_POSTS):
        slug = f"{slugify(title)}-s{idx + 1:02d}"
        if await db.posts.find_one({"slug": slug}):
            skipped += 1
            continue

        owner = author_docs[idx % len(author_docs)]
        cat_default = CATEGORY_MAP.get(category, CATEGORY_MAP["General"])
        content = _build_article_html(title, summary, category)

        post_type = "newsletter" if idx % 5 == 0 else ("daily" if idx % 4 == 0 else "article")
        post_doc = {
            "_id": ObjectId(),
            "slug": slug,
            "title": title,
            "category": category,
            "postType": post_type,
            "mainImage": cat_default["image"],
            "content": content,
            "summary": summary,
            "owner_id": str(owner["_id"]),
            "readTime": calculate_read_time(content),
            "date": now - timedelta(hours=idx * 14),
            "externalUrl": owner.get("websiteUrl"),
            "canonicalUrl": None,
            "tags": tags,
            "likes": likes,
            "whoLiked": [],
            "dislikes": max(0, likes // 12),
            "whoDisliked": [],
            "commentCount": 0,
            "views": views,
            "clicks": max(1, views // 6),
            "redirects": max(0, views // 14),
        }
        await db.posts.insert_one(post_doc)
        inserted += 1

    # Sync accurate postCount for each seeded author
    for author in author_docs:
        uid = str(author["_id"])
        count = await db.posts.count_documents({"owner_id": uid})
        await db.users.update_one({"_id": author["_id"]}, {"$set": {"postCount": count}})

    print(f"Seed complete: {inserted} blogs inserted, {skipped} skipped (already existed).")
    print(f"Demo author password (if you want to sign in): PaidPen@123")


if __name__ == "__main__":
    asyncio.run(seed())
