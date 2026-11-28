import os
import re
import json
from youtube_transcript_api import YouTubeTranscriptApi
from google import genai
from google.genai import types
from dotenv import load_dotenv
import hashlib
from pathlib import Path

# -----------------------------
# 🔐 Load API Key
# -----------------------------
load_dotenv()
client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(
        api_version="v1beta"
    )
)

MODEL_NAME = "gemini-2.5-flash"

# -----------------------------
# Evaluation Cache
# -----------------------------
RUBRIC_VERSION = "v3"

CACHE_DIR = Path(__file__).resolve().parent / ".learnauth_cache"
CACHE_DIR.mkdir(exist_ok=True)


# =====================================================
# 🎥 Transcript Extraction
# =====================================================
def get_transcript_with_pytube(url, languages=None):
    """
    Extracts transcript from YouTube video.
    Handles manual + auto-generated + fallback transcripts.
    """

    # Extract video ID
    if "youtu.be/" in url:
        video_id = url.split("/")[-1].split("?")[0]
    else:
        video_id = url.split("v=")[-1].split("&")[0]

    ytt = YouTubeTranscriptApi()
    transcript_list = ytt.list(video_id)

    transcript = None

    # Try preferred languages
    if languages:
        try:
            transcript = transcript_list.find_manually_created_transcript(languages)
        except:
            try:
                transcript = transcript_list.find_generated_transcript(languages)
            except:
                pass

    # Fallback: use any available transcript
    if transcript is None:
        try:
            available_languages = [t.language_code for t in transcript_list]
            transcript = transcript_list.find_transcript(available_languages)
        except:
            pass

    if transcript is None:
        raise Exception("No transcript found for video_id=" + video_id)

    fetched = transcript.fetch()

    try:
        full_text = " ".join([item["text"] for item in fetched if item.get("text")])
    except:
        full_text = " ".join([item.text for item in fetched if hasattr(item, "text")])

    return full_text.strip()


# =====================================================
# 🤖 Gemini Analysis
# =====================================================

def analyze_transcript_with_gemini(transcript_text):

    transcript_text = transcript_text.strip()

    if not transcript_text:
        raise ValueError("Transcript is empty.")

    # 1. Generate a unique cache key
    cache_input = (
        MODEL_NAME + RUBRIC_VERSION + transcript_text
    )

    cache_key = hashlib.sha256(
        cache_input.encode("utf-8")
    ).hexdigest()

    cache_file = CACHE_DIR / f"{cache_key}.json"

    # 2. Check whether evaluation already exists
    if cache_file.exists():
        try:
            cached_result = json.loads(
                cache_file.read_text(encoding="utf-8")
            )

            print("Using cached evaluation.")
            return cached_result

        except (json.JSONDecodeError, OSError):
            print("Invalid cache. Generating a new evaluation.")

    # 3. Evaluation prompt
    
    prompt = f"""
Evaluate this YouTube transcript for educational value.

Determine whether it genuinely teaches useful knowledge
or skills. Entertainment and ordinary gameplay are not
educational unless they contain meaningful instruction.

If not educational, set is_educational to false
and all scores to 1.

Otherwise, rate each criterion from 1-10:

- clarity: How clearly concepts are explained.
- concept_depth: How deeply concepts are covered.
- educational_relevance: How useful the knowledge is.
- engagement: How effectively presentation supports learning.

Use consistent standards:
1-2 Very poor, 3-4 Poor, 5-6 Average,
7-8 Good, 9-10 Excellent.

Evaluate only the transcript. Do not invent information.

Return JSON only:
{{
  "is_educational": true,
  "clarity": 7,
  "concept_depth": 7,
  "educational_relevance": 8,
  "engagement": 7,
  "summary": "Brief evaluation."
}}

Transcript:
\"\"\"{transcript_text[:15000]}\"\"\"
"""


    # 4. Generate Gemini evaluation
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            max_output_tokens=600,
            thinking_config=types.ThinkingConfig(
                thinking_budget=0
            )
        )
    )

    # Check Gemini response before JSON parsing
    print("\n--- GEMINI RESPONSE DEBUG ---")

    try:
        print("Response text:", repr(response.text))
    except Exception as e:
        print("Could not read response text:", e)

    print("Prompt feedback:", response.prompt_feedback)

    if response.candidates:
        candidate = response.candidates[0]
        print("Finish reason:", candidate.finish_reason)
        print("Safety ratings:", candidate.safety_ratings)

    print("--- END DEBUG ---\n")
    # Monitor token usage
    usage = response.usage_metadata

    if usage:
        print("Input tokens:", usage.prompt_token_count)
        print("Output tokens:", usage.candidates_token_count)
        print("Total tokens:", usage.total_token_count)
        print("Thinking tokens:", usage.thoughts_token_count)

    if not response.text:
        raise ValueError("Gemini returned an empty response.")

    # 5. Parse and validate response
    try:
        result = json.loads(response.text)

        if not isinstance(result, dict):
            raise ValueError("Gemini response must be a JSON object.")

        if not isinstance(result.get("is_educational"), bool):
            raise ValueError("Invalid educational classification.")

        score_fields = [
            "clarity",
            "concept_depth",
            "educational_relevance",
            "engagement"
        ]

        for field in score_fields:
            score = result[field]

            if isinstance(score, bool) or not isinstance(score, int):
                raise ValueError(f"Invalid score: {field}")

            if not 1 <= score <= 10:
                raise ValueError(f"Score out of range: {field}")

        if not isinstance(result.get("summary"), str):
            raise ValueError("Invalid summary.")

    except (json.JSONDecodeError, KeyError, TypeError) as e:
        raise ValueError(f"Invalid Gemini response: {e}")

    # 6. Calculate final Learning Index using Python
    if result["is_educational"]:

        overall = (
            result["clarity"] * 0.30 +
            result["concept_depth"] * 0.35 +
            result["educational_relevance"] * 0.25 +
            result["engagement"] * 0.10
        )

        result["overall_rating"] = round(overall, 2)

    else:
        for field in score_fields:
            result[field] = 1
        result["overall_rating"] = 0

    # 7. Save evaluation in cache
    try:
        cache_file.write_text(
            json.dumps(result, indent=4),
            encoding="utf-8"
        )
        print("Evaluation saved to cache.")

    except OSError as e:
        print(f"Cache could not be saved: {e}")

    return result