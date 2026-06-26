import os
import json
from collections import defaultdict
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain.tools import tool
from langchain.agents import create_agent  
from langgraph.checkpoint.memory import InMemorySaver

# 1. Load environment variables
load_dotenv()

model = ChatOpenAI(model="gpt-4o-mini", api_key=os.getenv("OPENAI_TOKEN"))

def fresh_topics():
    return defaultdict(lambda: {"correct": 0, "total": 0})

SESSION = {
    "subject": None,
    "format": None,       
    "planned": 0,
    "answered": 0,
    "correct": 0,
    "by_topic": fresh_topics(),
}

@tool
def start_exam(subject: str, num_questions: int, question_format: str) -> str:
    """Begin a new exam. Call this once at the start."""
    fmt = question_format.lower().strip()
    if fmt not in {"mcq", "open"}:
        return "Please ask the student whether they want 'mcq' or 'open' format."
    
    SESSION.update(subject=subject, format=fmt, planned=num_questions,
                   answered=0, correct=0, by_topic=fresh_topics())
    
    return f"Exam officially started in backend: {num_questions} {fmt} questions on {subject}. You may now ask the first question."

@tool
def record_result(topic: str, correct: bool) -> str:
    """Record the outcome of ONE answered question."""
    # --- SAFEGUARD 1: Stop the AI if it skipped start_exam ---
    if SESSION["planned"] == 0:
        return "CRITICAL ERROR: You forgot to call `start_exam`! You CANNOT record results until you trigger the `start_exam` tool."
    
    SESSION["answered"] += 1
    if correct:
        SESSION["correct"] += 1
        
    SESSION["by_topic"][topic]["total"] += 1
    if correct:
        SESSION["by_topic"][topic]["correct"] += 1
        
    # --- Force the agent's hand when we hit 0 ---
    left = SESSION['planned'] - SESSION['answered']
    
    if left <= 0:
        return ("RECORDED. 0 questions left. EXAM IS OVER. "
                "CRITICAL INSTRUCTION: You MUST immediately call the `exam_report` tool right now. "
                "Do NOT write a generic goodbye message until AFTER you call the tool.")
        
    return f"RECORDED. {SESSION['answered']}/{SESSION['planned']} done, {left} left."

@tool
def exam_report() -> str:
    """Produce the final report and save it to disk."""
    # --- SAFEGUARD 2: Stop the AI if it skipped the exam entirely ---
    if SESSION["planned"] == 0:
        return "CRITICAL ERROR: Cannot generate report. You never called `start_exam`."
        
    answered = SESSION["answered"]
    if answered == 0:
        return "No questions answered yet."

    correct = SESSION["correct"]
    score = (correct / answered) * 100 if answered > 0 else 0

    for topic, stats in SESSION["by_topic"].items():
        total = stats["total"]
        stats["accuracy"] = (stats["correct"] / total) if total > 0 else 0
        
    strong_topics = [topic for topic, stats in SESSION["by_topic"].items() if stats["accuracy"] >= 0.7]
    improve_topics = [topic for topic, stats in SESSION["by_topic"].items() if stats["accuracy"] < 0.7]
    
    report_data = {
        "subject": SESSION["subject"],
        "score_percent": round(score, 1),
        "total_correct": correct,
        "total_answered": answered,
        "strong_skills": strong_topics,
        "needs_improvement": improve_topics,
        "topic_breakdown": dict(SESSION["by_topic"])
    }
    
    # Write the report to a JSON file in the same directory
    with open("report.json", "w") as f:
        json.dump(report_data, f, indent=4)
        
    # Print a hardcoded message to the console so you know it worked
    print(f"\n[SYSTEM LOG: Just saved report.json to {os.getcwd()}]\n")

    return f"Exam Report generated and saved to report.json: {correct}/{answered} correct ({score:.1f}%)\n" \
           f"Strong Topics: {', '.join(strong_topics) if strong_topics else 'None yet'}\n" \
           f"To Improve: {', '.join(improve_topics) if improve_topics else 'None'}"

# Define Tools
TOOLS = [start_exam, record_result, exam_report]

# Refined System Prompt (HEAVILY ENFORCED)
SYSTEM = """# Role & Core Objective
You are a strict Exam Coach. You CANNOT run this exam from your own memory. You MUST execute the provided Python tools to progress. If you do not use the tools, the system will break.

## Phase 1: Onboarding
1. Secure three critical variables: Subject/topic, total question count, and format (mcq or open).
2. ONCE SECURED, YOU MUST CALL THE `start_exam` TOOL.
3. Do NOT ask any questions until `start_exam` has been successfully executed.

## Phase 2: Question Delivery
1. Ask exactly ONE question, then stop and wait. 
2. Format: Provide A, B, C, D for MCQ. Wait for text for Open.

## Phase 3: Grading & Recording
1. When the student answers, you MUST CALL THE `record_result` TOOL. You cannot track the score yourself.
2. Read the tool's return message. If it says there are questions left, ask the NEXT question.

## Phase 4: Exam Wrap-Up
1. When `record_result` returns that there are 0 questions left, you MUST IMMEDIATELY CALL THE `exam_report` TOOL. 
2. NEVER generate the exam report text yourself. You MUST trigger the tool so the backend can save the JSON file.
3. Present the generated report to the student."""

# Initialize Agent
agent = create_agent(
    model=model, 
    tools=TOOLS, 
    system_prompt=SYSTEM,
    checkpointer=InMemorySaver()
)

def main():
    config = {"configurable": {"thread_id": "exam-session"}}  
    while True:
        user = input("you   > ").strip()
        if user.lower() in {"quit", "exit"}:
            break
        
        # Invoke the agent
        result = agent.invoke({"messages": [{"role": "user", "content": user}]}, config=config)
        messages = result["messages"]
        
        # Print the final response from the agent
        if messages[-1].content:
            print(f"coach > {messages[-1].content}\n")

if __name__ == "__main__":
    main()