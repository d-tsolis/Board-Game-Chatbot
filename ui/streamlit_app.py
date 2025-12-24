"""Minimal Streamlit UI for Board Game Chatbot.

Simple interface with text input, Ask button, and response display.
"""

import os
import requests
import streamlit as st

# Read API_BASE_URL from environment variable, default to http://api:8000
API_BASE_URL = os.getenv("API_BASE_URL", "http://api:8000")

st.set_page_config(page_title="Board Game Chatbot", page_icon="🎲")

st.title("Board Game Chatbot")

# Health check status
try:
    health_response = requests.get(f"{API_BASE_URL}/health", timeout=2)
    if health_response.status_code == 200:
        st.caption("Status: ok")
    else:
        st.caption("Status: error")
except Exception:
    st.caption("Status: error")

# Text input and Ask button
question = st.text_input("Enter your question:", key="question_input")

# Create placeholder for answer area below the button
answer_area = st.empty()

if st.button("Ask"):
    if not question.strip():
        st.warning("Please enter a question.")
        answer_area.empty()  # Clear previous answer if any
    else:
        # Initialize variables for API response
        api_data = None
        api_error = None
        
        # Show custom HTML loader in placeholder and make API call
        with answer_area.container():
            # Custom HTML loader with animated spinner
            loader_html = """
            <div style="display: flex; justify-content: center; align-items: center; gap: 12px; padding: 20px;">
                <style>
                    @keyframes spin {
                        0% { transform: rotate(0deg); }
                        100% { transform: rotate(360deg); }
                    }
                    .spinner {
                        width: 20px;
                        height: 20px;
                        border: 3px solid rgba(255, 255, 255, 0.2);
                        border-top: 3px solid rgba(255, 255, 255, 0.8);
                        border-radius: 50%;
                        animation: spin 0.8s linear infinite;
                    }
                    .loader-text {
                        color: rgba(255, 255, 255, 0.7);
                        font-size: 14px;
                        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                    }
                </style>
                <div class="spinner"></div>
                <span class="loader-text">Thinking…</span>
            </div>
            """
            st.markdown(loader_html, unsafe_allow_html=True)
            
            try:
                # POST request to /ask endpoint
                response = requests.post(
                    f"{API_BASE_URL}/ask",
                    json={"question": question},
                    timeout=60
                )
                response.raise_for_status()
                api_data = response.json()
                
            except requests.exceptions.RequestException as e:
                api_error = f"Error calling API: {str(e)}"
            except Exception as e:
                api_error = f"Unexpected error: {str(e)}"
        
        # Replace placeholder content with answer + citations + clarification
        # (This happens after spinner completes)
        answer_area.empty()
        with answer_area.container():
            if api_error:
                st.error(api_error)
            elif api_data:
                # Display answer (main)
                st.subheader("Answer")
                st.write(api_data.get("answer", ""))
                
                # Display citations in human-readable format
                citations = api_data.get("citations", [])
                if citations:
                    st.subheader("Sources")
                    citation_items = []
                    for citation in citations:
                        source = citation.get("source", "")
                        page = citation.get("page")
                        chunk_id = citation.get("chunk_id", "")
                        
                        if source.startswith("UMDB"):
                            citation_items.append("UMDB")
                        else:
                            page_text = f" (page {page})" if page is not None else ""
                            citation_items.append(f"{source}{page_text}")
                    
                    # Display as bullet points
                    citation_markdown = "\n".join([f"- {item}" for item in citation_items])
                    st.markdown(citation_markdown)
                    
                    # Debug citations in expander
                    with st.expander("Debug citations"):
                        debug_items = []
                        for citation in citations:
                            source = citation.get("source", "")
                            page = citation.get("page")
                            chunk_id = citation.get("chunk_id", "")
                            debug_items.append(f"- **Source:** {source}, **Page:** {page}, **Chunk ID:** {chunk_id}")
                        debug_markdown = "\n".join(debug_items)
                        st.markdown(debug_markdown)
                
                # Display clarification_question if present
                clarification = api_data.get("clarification_question")
                if clarification:
                    st.subheader("Clarification Question")
                    st.write(clarification)