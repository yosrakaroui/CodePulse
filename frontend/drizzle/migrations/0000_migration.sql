CREATE TABLE public.projects (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL DEFAULT auth.uid(),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 100),
  source text NOT NULL CHECK (source IN ('github','gitlab','zip','git_url')),
  repo_url text CHECK (repo_url IS NULL OR char_length(repo_url) <= 500),
  branch text CHECK (branch IS NULL OR char_length(branch) <= 200),
  file_path text,
  file_size bigint,
  status text NOT NULL DEFAULT 'pending_fetch',
  created_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.projects TO authenticated;
GRANT ALL ON public.projects TO service_role;
ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;
CREATE POLICY "own select" ON public.projects FOR SELECT TO authenticated USING (auth.uid() = user_id);
CREATE POLICY "own insert" ON public.projects FOR INSERT TO authenticated WITH CHECK (auth.uid() = user_id);
CREATE POLICY "own update" ON public.projects FOR UPDATE TO authenticated USING (auth.uid() = user_id);
CREATE POLICY "own delete" ON public.projects FOR DELETE TO authenticated USING (auth.uid() = user_id);

CREATE POLICY "own uploads read" ON storage.objects FOR SELECT TO authenticated USING (bucket_id = 'project-uploads' AND (storage.foldername(name))[1] = auth.uid()::text);
CREATE POLICY "own uploads insert" ON storage.objects FOR INSERT TO authenticated WITH CHECK (bucket_id = 'project-uploads' AND (storage.foldername(name))[1] = auth.uid()::text);
CREATE POLICY "own uploads delete" ON storage.objects FOR DELETE TO authenticated USING (bucket_id = 'project-uploads' AND (storage.foldername(name))[1] = auth.uid()::text);