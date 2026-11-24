--
-- PostgreSQL database dump
--

\restrict EEjc65mcWO1ZSWKakAgtuh7JhKATEJes2L7tdzuXb5Z3A5oPKZtgCcvGfmue7dS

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
-- Name: categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.categories (
    id bigint NOT NULL,
    name character varying(150) NOT NULL,
    description text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT categories_description_check CHECK ((btrim(description) <> ''::text)),
    CONSTRAINT categories_name_check CHECK ((btrim((name)::text) <> ''::text))
);


--
-- Name: categories_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.categories ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.categories_id_seq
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
-- Name: document_classifications; Type: TABLE; Schema: public; Owner: -
--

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
    CONSTRAINT document_classifications_confidence_check CHECK (((confidence >= (0.0)::double precision) AND (confidence <= (1.0)::double precision))),
    CONSTRAINT document_classifications_model_name_check CHECK ((btrim(model_name) <> ''::text)),
    CONSTRAINT document_classifications_model_parameters_check CHECK ((jsonb_typeof(model_parameters) = 'object'::text)),
    CONSTRAINT document_classifications_review_threshold_check CHECK (((review_threshold >= (0.0)::double precision) AND (review_threshold <= (1.0)::double precision))),
    CONSTRAINT document_classifications_scores_by_category_check CHECK ((jsonb_typeof(scores_by_category) = 'object'::text))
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
-- Name: document_texts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_texts (
    document_id bigint NOT NULL,
    extracted_text text NOT NULL,
    cleaned_text text NOT NULL
);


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
    publication_year smallint,
    status text DEFAULT 'uploaded'::text NOT NULL,
    processing_stage text,
    processing_error text,
    uploaded_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    keywords text[] DEFAULT ARRAY[]::text[] NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    category_id bigint,
    summary text,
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


--
-- Name: revoked_access_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.revoked_access_tokens (
    token_id text NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id bigint NOT NULL,
    name character varying(120) NOT NULL,
    email text NOT NULL,
    password_hash text NOT NULL,
    role text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT users_email_domain_check CHECK (((email = lower(email)) AND (email ~ '^[^@[:space:]]+@correounivalle[.]edu[.]co$'::text))),
    CONSTRAINT users_name_check CHECK ((btrim((name)::text) <> ''::text)),
    CONSTRAINT users_role_check CHECK ((role = ANY (ARRAY['consultor'::text, 'administrador'::text])))
);


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.users ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.users_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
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
-- Name: categories categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_pkey PRIMARY KEY (id);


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
-- Name: document_classifications document_classifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_classifications
    ADD CONSTRAINT document_classifications_pkey PRIMARY KEY (document_id);


--
-- Name: document_texts document_texts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_texts
    ADD CONSTRAINT document_texts_pkey PRIMARY KEY (document_id);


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
-- Name: revoked_access_tokens revoked_access_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.revoked_access_tokens
    ADD CONSTRAINT revoked_access_tokens_pkey PRIMARY KEY (token_id);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: idx_categories_normalized_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_categories_normalized_name ON public.categories USING btree (lower(btrim((name)::text)));


--
-- Name: idx_document_classifications_predicted_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_document_classifications_predicted_category ON public.document_classifications USING btree (predicted_category_id);


--
-- Name: idx_documents_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_documents_category_id ON public.documents USING btree (category_id);


--
-- Name: idx_documents_is_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_documents_is_active ON public.documents USING btree (is_active);


--
-- Name: idx_documents_keywords; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_documents_keywords ON public.documents USING gin (keywords);


--
-- Name: idx_revoked_access_tokens_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_revoked_access_tokens_expires_at ON public.revoked_access_tokens USING btree (expires_at);


--
-- Name: idx_users_is_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_users_is_active ON public.users USING btree (is_active);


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
-- Name: document_classifications document_classifications_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_classifications
    ADD CONSTRAINT document_classifications_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: document_classifications document_classifications_predicted_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_classifications
    ADD CONSTRAINT document_classifications_predicted_category_id_fkey FOREIGN KEY (predicted_category_id) REFERENCES public.categories(id) ON DELETE RESTRICT;


--
-- Name: document_texts document_texts_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_texts
    ADD CONSTRAINT document_texts_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.documents(id) ON DELETE CASCADE;


--
-- Name: documents documents_category_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT documents_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.categories(id) ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--

\unrestrict EEjc65mcWO1ZSWKakAgtuh7JhKATEJes2L7tdzuXb5Z3A5oPKZtgCcvGfmue7dS

