# RAG_XSS_Detection

### **Project Overview**

This project uses a Retrieval-Augmented Generation (RAG) approach to detect Cross-Site Scripting (XSS) vulnerabilities in web applications. The tool uses Ollama to analyze code and retrieve relevant cybersecurity documentation to provide additional context for its predictions.

The project will be tested using a dataset of safe and vulnerable XSS test cases, as well as live testing against intentionally vulnerable web applications such as DVWA and OWASP Juice Shop. The results will be compared with a traditional detection tool and a standard LLM to evaluate the effectiveness of using retrieved security information


**Requirements**

* Python
* Ollama

### Running the Tool 

1. **Build the knowlege base**
2. **Run the RAG Detector on the Dataset**
3. **View the results**
