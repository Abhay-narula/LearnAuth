import streamlit as st
from learn_auth_engine import recommend_videos, export_to_csv

st.set_page_config(page_title="LearnAuth",page_icon="Ace.png",layout="wide")
left_col, right_col = st.columns([2, 1])

# LEFT SIDE 
with left_col:
    st.title("LearnAuth")
    st.info("LearnAuth takes YouTube link and gives the learning index of the video")

    st.subheader("Enter the Video Details:")
    video_url = st.text_input(
        "Enter the YouTube video link",
        placeholder="https://www.youtube.com/watch?........"
    )

    analyse_button_left = st.button("Analyse Video")

    st.header("Analysis Details")

    if analyse_button_left and video_url:
        with st.spinner("Processing... Please wait..."):

            try:
                from learn_auth_engine import (
                    get_transcript_with_pytube,
                    analyze_transcript_with_gemini
                )

                # 1. Extract transcript
                transcript = get_transcript_with_pytube(video_url)

                # 2. Analyze using Gemini
                result = analyze_transcript_with_gemini(transcript)

                # 3. Convert rating (1–10 → 0–100)
                overall_score = round(float(result["overall_rating"]) * 10)

                # 4. Classification logic
                if not result["is_educational"]:
                    classification = "Not Educational Content"
                elif overall_score >= 80:
                    classification = "Highly Educational"
                elif overall_score >= 50:
                    classification = "Moderately Educational"
                else:
                    classification = "Low Educational Value"

                # 5. Display Results
                st.subheader("Learning Index Score:")

                # Correct dynamic progress bar (0–100)
                progress_bar = st.progress(0)
                progress_bar.progress(overall_score)

                col1, col2 = st.columns(2)
                with col1:
                    st.metric(label="Classification", value=classification)
                with col2:
                    st.metric(label="Score", value=f"{overall_score} / 100")

                st.subheader("Explanation")
                st.write(result.get("summary", "No summary available."))

            except Exception as e:
                st.error(f"Error occurred: {str(e)}")
# RIGHT SIDE  WORKING BACKEND SEARCH + OUTPUT
with right_col:
    st.subheader("Search for recommended videos by Topic")
    topic = st.text_input( "Enter the Youtube topic",
        placeholder="Machine Learning, Python, Data Structures...",
        key="right_search")
    analyse_button_right = st.button("Analyse Video", key="right_button")
    st.caption("Run the analysis again to discover new videos. " "Previously evaluated videos use cached scores.")
    if analyse_button_right and topic:
        with st.spinner("Running backend analysis..."):
            ranked_df = recommend_videos(topic)
            if ranked_df is None:
                st.error("No suitable videos found.")
            else:
                st.success("Backend Output Generated")
                # Save dataframe in session so it persists across reruns
                st.session_state.ranked_df = ranked_df
    # DISPLAY RESULTS    
    if "ranked_df" in st.session_state:
        if "ranked_df" in st.session_state:
            csv = export_to_csv(st.session_state.ranked_df, topic)

            st.download_button(
                label="Download Recommendations as CSV",
                data=csv,
                file_name="learnauth_recommendations.csv",
                mime="text/csv"
            )
        ranked_df = st.session_state.ranked_df
        st.markdown("### Recommended Videos")
        for idx, row in ranked_df.iterrows():
            col1, col2 = st.columns([1, 6])
            with col1:
                st.markdown(f"**{row['Rank']}**")
            with col2:
                if st.button(row["Video Title"], key=f"video_{idx}"):
                    st.session_state.selected_video = idx 
        # OPEN DIALOG IF VIDEO SELECTED
        if "selected_video" in st.session_state:
            video_details = ranked_df.iloc[st.session_state.selected_video]
            @st.dialog("Video Details")
            def show_details():
                st.markdown(f"### {video_details['Video Title']}")
                st.markdown(f"**Channel:** {video_details['Channel']}")
                st.markdown(f"**Link:** {video_details['Link']}")
                st.markdown("---")
                st.markdown("### Scoring Metrics")
                col1, col2 = st.columns(2)
                with col1:
                    st.metric("Clarity", video_details["clarity"])
                    st.metric("Engagement", video_details["engagement"])

                with col2:
                    st.metric("Concept Depth", video_details["concept_depth"])
                    st.metric(
                        "Educational Relevance",
                        video_details["educational_relevance"]
                    )
                st.markdown("---")
                st.metric("Learning Index", f'{video_details["overall_rating"]}/10')
                if "summary" in video_details:
                    st.markdown("### Summary")
                    st.write(video_details["summary"])
                if st.button("Close"):
                    del st.session_state.selected_video
            show_details()