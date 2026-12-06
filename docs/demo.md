# Demo Walkthrough

Follow these steps to demonstrate the end-to-end AI Document Assistant workflow once services are running (`docker compose up --build` or manual local startup):

1. **Register & Sign In**:
   - Open `http://localhost:5173`.
   - Switch to **Register**, create an account, and sign in. Verify the sidebar displays your user profile and JWT-protected routes become accessible.
2. **Create a Knowledge Base**:
   - Navigate to **Knowledge Bases** and create e.g. `Company Policies`.
3. **Upload & Inspect Documents**:
   - Navigate to **Documents** (or upload directly inside **Knowledge Bases**).
   - Upload sample files from `evaluation/documents/` or PDF/DOCX documents.
   - Click **Inspect** on any indexed document to verify extracted text and page-level metadata (page numbers shown for PDFs; omitted for Markdown/DOCX/TXT).
4. **Ask Grounded Questions with Citations**:
   - Navigate to **AI Chat**, select your Knowledge Base, and ask a question in English or Indonesian (e.g., *"Berapa hari hak cuti tahunan sesuai Pasal 12?"* or *"What causes ERR-4092?"*).
   - Watch the streamed response and expand the **Citation Cards** below the answer to verify filename, page number (when available), similarity score, and source excerpt.
   - Ask an out-of-scope question (e.g., *"What is the CEO's personal phone number?"*) to verify the assistant refuses to fabricate facts or citations.
5. **Verify Dashboard & History**:
   - Check **Dashboard** to confirm real document counts, vector chunks, and recent activity.
   - Check **History** to reopen or delete a conversation.
