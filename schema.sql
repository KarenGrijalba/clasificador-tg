--
-- PostgreSQL database dump
--

\restrict XY2ABe1kxrdwE8IHqG97XFA4XyQp8T0UCKZyEQp7IDhIV8hzBvtiwqQ7HQ8HFQW

-- Dumped from database version 18.6
-- Dumped by pg_dump version 18.6

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: authors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.authors (
    id bigint NOT NULL,
    name text NOT NULL
);


--
-- Name: authors_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.authors ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.authors_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: document_authors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_authors (
    document_id bigint NOT NULL,
    author_id bigint NOT NULL,
    "position" integer NOT NULL
);


--
-- Name: document_code_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.document_code_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: document_term_weights; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_term_weights (
    run_id bigint NOT NULL,
    document_id bigint NOT NULL,
    column_index integer NOT NULL,
    value double precision NOT NULL
);


--
-- Name: document_texts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_texts (
    document_id bigint NOT NULL,
    extracted_text text NOT NULL,
    cleaned_text text NOT NULL
);


--
-- Name: document_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_tokens (
    document_id bigint NOT NULL,
    "position" integer NOT NULL,
    token text NOT NULL,
    stem text NOT NULL
);


--
-- Name: categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.categories (
    id bigint NOT NULL,
    name character varying(150) NOT NULL,
    description text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT categories_name_not_empty CHECK ((btrim(name) <> ''::text)),
    CONSTRAINT categories_description_not_empty CHECK ((btrim(description) <> ''::text))
);

ALTER TABLE public.categories ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.categories_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_pkey PRIMARY KEY (id);

CREATE UNIQUE INDEX idx_categories_normalized_name
ON public.categories (lower(btrim(name)));

--
-- Name: documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.documents (
    id bigint NOT NULL,
    code character varying(30) NOT NULL,
    original_filename text NOT NULL,
    pdf_data bytea NOT NULL,
    sha256 character(64) NOT NULL,
    page_count integer,
    title text,
    summary text,
    publication_year smallint,
    category_id bigint,
    status text DEFAULT 'uploaded'::text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    processing_stage text,
    processing_error text,
    uploaded_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    keywords text[] DEFAULT ARRAY[]::text[] NOT NULL,
    CONSTRAINT documents_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.categories(id) ON DELETE RESTRICT,
    CONSTRAINT documents_page_count_check CHECK ((page_count > 0)),
    CONSTRAINT documents_status_check CHECK ((status = ANY (ARRAY['uploaded'::text, 'processing'::text, 'processed'::text, 'error'::text])))
);


--
-- Name: documents_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.documents ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.documents_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE INDEX idx_documents_category_id
ON public.documents (category_id);


--
-- Name: representation_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.representation_documents (
    run_id bigint NOT NULL,
    document_id bigint NOT NULL,
    row_index integer NOT NULL
);


--
-- Name: representation_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.representation_runs (
    id bigint NOT NULL,
    technique text NOT NULL,
    parameters jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    is_active boolean DEFAULT false NOT NULL,
    CONSTRAINT representation_runs_technique_check CHECK ((technique = ANY (ARRAY['bow'::text, 'tfidf'::text])))
);


--
-- Name: representation_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.representation_runs ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.representation_runs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: representation_vocabulary; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.representation_vocabulary (
    run_id bigint NOT NULL,
    column_index integer NOT NULL,
    term text NOT NULL,
    idf_value double precision
);


--
-- Name: authors authors_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.authors
    ADD CONSTRAINT authors_name_key UNIQUE (name);


--
-- Name: authors authors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.authors
    ADD CONSTRAINT authors_pkey PRIMARY KEY (id);


--
-- Name: document_authors document_authors_document_id_author_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_authors
    ADD CONSTRAINT document_authors_document_id_author_id_key UNIQUE (document_id, author_id);


--
-- Name: document_authors document_authors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_authors
    ADD CONSTRAINT document_authors_pkey PRIMARY KEY (document_id, "position");


--
-- Name: document_term_weights document_term_weights_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_term_weights
    ADD CONSTRAINT document_term_weights_pkey PRIMARY KEY (run_id, document_id, column_index);


--
-- Name: document_texts document_texts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_texts
    ADD CONSTRAINT document_texts_pkey PRIMARY KEY (document_id);


--
-- Name: document_tokens document_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_tokens
    ADD CONSTRAINT document_tokens_pkey PRIMARY KEY (document_id, "position");


--
-- Name: documents documents_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT documents_code_key UNIQUE (code);


--
-- Name: documents documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT documents_pkey PRIMARY KEY (id);


--
-- Name: documents documents_sha256_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT documents_sha256_key UNIQUE (sha256);


--
-- Name: representation_documents representation_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.representation_documents
    ADD CONSTRAINT representation_documents_pkey PRIMARY KEY (run_id, document_id);


--
-- Name: representation_documents representation_documents_run_id_row_index_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.representation_documents
    ADD CONSTRAINT representation_documents_run_id_row_index_key UNIQUE (run_id, row_index);


--
-- Name: representation_runs representation_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.representation_runs
    ADD CONSTRAINT representation_runs_pkey PRIMARY KEY (id);


--
-- Name: representation_vocabulary representation_vocabulary_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.representation_vocabulary
    ADD CONSTRAINT representation_vocabulary_pkey PRIMARY KEY (run_id, column_index);


--
-- Name: representation_vocabulary representation_vocabulary_run_id_term_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.representation_vocabulary
    ADD CONSTRAINT representation_vocabulary_run_id_term_key UNIQUE (run_id, term);


--
-- Name: idx_documents_keywords; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_documents_keywords ON public.documents USING gin (keywords);

--
-- Name: idx_documents_is_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_documents_is_active ON public.documents USING btree (is_active);

--
-- Name: one_active_run_per_technique; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX one_active_run_per_technique ON public.representation_runs USING btree (technique) WHERE is_active;


--
-- Name: document_authors document_authors_author_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_authors
    ADD CONSTRAINT document_authors_author_id_fkey FOREIGN KEY (author_id) REFERENCES public.authors(id);


--
-- Name: document_authors document_authors_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_authors
    ADD CONSTRAINT document_authors_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_term_weights document_term_weights_run_id_column_index_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_term_weights
    ADD CONSTRAINT document_term_weights_run_id_column_index_fkey FOREIGN KEY (run_id, column_index) REFERENCES public.representation_vocabulary(run_id, column_index) ON DELETE CASCADE;


--
-- Name: document_term_weights document_term_weights_run_id_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_term_weights
    ADD CONSTRAINT document_term_weights_run_id_document_id_fkey FOREIGN KEY (run_id, document_id) REFERENCES public.representation_documents(run_id, document_id) ON DELETE CASCADE;


--
-- Name: document_texts document_texts_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_texts
    ADD CONSTRAINT document_texts_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_tokens document_tokens_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_tokens
    ADD CONSTRAINT document_tokens_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: representation_documents representation_documents_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.representation_documents
    ADD CONSTRAINT representation_documents_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.documents(id);


--
-- Name: representation_documents representation_documents_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.representation_documents
    ADD CONSTRAINT representation_documents_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.representation_runs(id) ON DELETE CASCADE;


--
-- Name: representation_vocabulary representation_vocabulary_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.representation_vocabulary
    ADD CONSTRAINT representation_vocabulary_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.representation_runs(id) ON DELETE CASCADE;


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id bigint NOT NULL,
    name character varying(120) NOT NULL CHECK (btrim(name) <> ''),
    email text NOT NULL,
    password_hash text NOT NULL,
    role text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT users_email_domain_check CHECK (
        email = lower(email)
        AND email ~ '^[^@[:space:]]+@correounivalle[.]edu[.]co$'
    ),
    CONSTRAINT users_role_check CHECK (
        role = ANY (ARRAY['consultor'::text, 'administrador'::text])
    )
);

ALTER TABLE public.users ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.users_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);

CREATE INDEX idx_users_is_active ON public.users (is_active);

CREATE TABLE public.revoked_access_tokens (
    token_id text NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT revoked_access_tokens_pkey PRIMARY KEY (token_id)
);

CREATE INDEX idx_revoked_access_tokens_expires_at
ON public.revoked_access_tokens (expires_at);

CREATE TABLE public.document_classifications (
    document_id bigint NOT NULL,
    predicted_category_id bigint NOT NULL,
    model_name text NOT NULL,
    model_parameters jsonb DEFAULT '{}'::jsonb NOT NULL,
    scores_by_category jsonb NOT NULL,
    confidence double precision NOT NULL,
    review_threshold double precision NOT NULL,
    artifact_sha256 character(64),
    classified_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT document_classifications_pkey PRIMARY KEY (document_id),
    CONSTRAINT document_classifications_model_name_check
        CHECK (btrim(model_name) <> ''::text),
    CONSTRAINT document_classifications_model_parameters_check
        CHECK (jsonb_typeof(model_parameters) = 'object'::text),
    CONSTRAINT document_classifications_scores_by_category_check
        CHECK (jsonb_typeof(scores_by_category) = 'object'::text),
    CONSTRAINT document_classifications_confidence_check
        CHECK ((confidence >= 0.0) AND (confidence <= 1.0)),
    CONSTRAINT document_classifications_review_threshold_check
        CHECK ((review_threshold >= 0.0) AND (review_threshold <= 1.0)),
    CONSTRAINT document_classifications_document_id_fkey
        FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE,
    CONSTRAINT document_classifications_predicted_category_id_fkey
        FOREIGN KEY (predicted_category_id) REFERENCES public.categories(id)
        ON DELETE RESTRICT
);

CREATE INDEX idx_document_classifications_predicted_category
ON public.document_classifications (predicted_category_id);


--
-- PostgreSQL database dump complete
--

\unrestrict XY2ABe1kxrdwE8IHqG97XFA4XyQp8T0UCKZyEQp7IDhIV8hzBvtiwqQ7HQ8HFQW

