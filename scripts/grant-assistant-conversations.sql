-- Apply after 0015_assistant_conversations using the designated migrator.
BEGIN;
REVOKE ALL ON public.assistant_conversations, public.assistant_conversation_turns
    FROM PUBLIC, :"app_role";
GRANT SELECT, INSERT, DELETE ON public.assistant_conversations TO :"app_role";
GRANT UPDATE (title_enc, revision, turn_count, updated_at, expires_at)
    ON public.assistant_conversations TO :"app_role";
GRANT SELECT, INSERT ON public.assistant_conversation_turns TO :"app_role";
COMMIT;
