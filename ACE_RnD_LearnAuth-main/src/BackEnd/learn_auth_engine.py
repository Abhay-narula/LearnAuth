import os
import requests
import pandas as pd
from gemini_processing import (
    get_transcript_with_pytube,
    analyze_transcript_with_gemini
)
from dotenv import load_dotenv

# -----------------------------
# 🔐 Load API Keys
# -----------------------------
load_dotenv()
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")


# -----------------------------
# 🎥 YouTube Search Function
# -----------------------------

def search_youtube(topic, max_results=5):
    url = "https://www.googleapis.com/youtube/v3/search"

    params = {
        "part": "snippet",
        "q": topic,
        "type": "video",
        "videoCaption": "closedCaption",
        "videoDuration": "medium",
        "order": "relevance",
        "relevanceLanguage": "en",
        "safeSearch": "moderate",
        "maxResults": max_results,
        "key": YOUTUBE_API_KEY
    }

    response = requests.get(url, params=params, timeout=15)
    data = response.json()

    if "error" in data:
        raise Exception(data["error"]["message"])

    videos = []

    for item in data.get("items", []):
        video_id = item["id"]["videoId"]
        title = item["snippet"]["title"]
        channel = item["snippet"]["channelTitle"]

        videos.append({
            "title": title,
            "channel": channel,
            "link": f"https://www.youtube.com/watch?v={video_id}"
        })

    return videos



# -----------------------------
# 🏆 Recommendation Engine
# -----------------------------

def recommend_videos(topic, max_results=12, limit=5):

    videos = search_youtube(topic, max_results=max_results)

    results = []

    for video in videos:
        if len(results) >= limit:
            break

        try:
            transcript = get_transcript_with_pytube(
                video["link"],
                languages=['en', 'hi']
            )

            rating = analyze_transcript_with_gemini(transcript)

            # Skip videos that are not educational
            if not rating.get("is_educational", False):
                continue

            results.append({
                "Video Title": video["title"],
                "Channel": video["channel"],
                "Link": video["link"],
                **rating
            })

        except Exception as e:
            print(f"Skipping video: {video['title']}")
            print(f"Reason: {e}")

            if "RESOURCE_EXHAUSTED" in str(e) or "429" in str(e):
                print("Gemini quota exhausted. Stopping recommendations.")
                break

            continue

    if not results:
        return None

    df = pd.DataFrame(results)

    print("\n--- RECOMMENDATION DATA DEBUG ---")
    print("Available columns:", df.columns.tolist())
    print(df.head())
    print("--- END DEBUG ---\n")

    # Use the weighted Learning Index
    df["personal_score"] = df["overall_rating"]

    # Rank videos by score, using educational relevance and clarity as tie-breakers
    ranked = df.sort_values(
        by=["personal_score", "educational_relevance", "clarity"],
        ascending=[False, False, False]
    ).reset_index(drop=True)

    ranked.insert(0, "Rank", ranked.index + 1)

    return ranked



# -----------------------------
# 📥 CSV Export Utility
# -----------------------------

def export_to_csv(ranked_df, topic):
    export_df = ranked_df[[
        "Rank",
        "Video Title",
        "Channel",
        "Link",
        "clarity",
        "concept_depth",
        "educational_relevance",
        "engagement",
        "overall_rating"
    ]].rename(columns={
        "clarity": "Clarity",
        "concept_depth": "Concept Depth",
        "educational_relevance": "Educational Relevance",
        "engagement": "Engagement",
        "overall_rating": "Learning Index"
    })

    return export_df.to_csv(index=False).encode("utf-8")