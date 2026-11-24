import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { KEYS, publicApi } from '../../api/recruitment';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import FormField from '../../components/ui/FormField';
import { AlertIcon, CheckCircleIcon, ChevronLeftIcon, SearchIcon } from '../../components/ui/icons';
import { CV_MAX_BYTES } from '../../features/recruitment/constants';
import { showFormError } from '../../features/recruitment/formErrors';
import { errorMessage } from '../../features/recruitment/messages';
import { formatDate } from '../../lib/format';

const FIELDS = ['full_name', 'email', 'phone', 'cover_letter', 'cv'];

const BANNER_TITLES = {
  duplicate_application: 'Already applied',
  job_not_open: 'Applications closed',
  invalid_file: 'CV not accepted',
  throttled: 'Too many applications',
};

function isPdf(file) {
  return file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');
}

const schema = z.object({
  full_name: z.string().trim().min(1, 'Your full name is required.').max(150, 'At most 150 characters.'),
  email: z
    .string()
    .trim()
    .min(1, 'Your email is required.')
    .max(254, 'At most 254 characters.')
    .pipe(z.email('Enter a valid email address.')),
  phone: z.string().trim().max(30, 'At most 30 characters.'),
  cover_letter: z.string().trim().max(5000, 'At most 5000 characters.'),
  cv: z.any().superRefine((files, ctx) => {
    const file = files?.[0];
    if (!file) ctx.addIssue({ code: 'custom', message: 'Attach your CV as a PDF.' });
    else if (!isPdf(file)) ctx.addIssue({ code: 'custom', message: 'The CV must be a PDF file.' });
    else if (file.size > CV_MAX_BYTES) ctx.addIssue({ code: 'custom', message: 'The CV must be at most 5 MB.' });
  }),
});

function BackLink({ slug }) {
  return (
    <Link to={`/careers/${slug}`} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
      <ChevronLeftIcon className="h-4 w-4" />
      All open positions
    </Link>
  );
}

function ApplyForm({ slug, job, onApplied }) {
  const [banner, setBanner] = useState(null); // {title, message}
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { full_name: '', email: '', phone: '', cover_letter: '', cv: undefined },
  });

  const mutation = useMutation({
    mutationFn: (values) => {
      const body = new FormData();
      body.append('job', String(job.id));
      body.append('full_name', values.full_name);
      body.append('email', values.email);
      body.append('phone', values.phone);
      body.append('cover_letter', values.cover_letter);
      body.append('cv', values.cv[0]);
      return publicApi.apply(slug, body);
    },
    onSuccess: (result, values) => onApplied({ ...result, full_name: values.full_name, email: values.email }),
    onError: (error) => {
      const code = error.status === 429 ? 'throttled' : error.code;
      showFormError(error, setError, FIELDS, (message) =>
        setBanner({ title: BANNER_TITLES[code], message: BANNER_TITLES[code] ? errorMessage(error) : message }),
      );
    },
  });

  return (
    <form
      noValidate
      className="space-y-4"
      onSubmit={handleSubmit((values) => {
        setBanner(null);
        mutation.mutate(values);
      })}
    >
      {banner && (
        <Alert tone={banner.title === BANNER_TITLES.throttled ? 'warning' : 'danger'} title={banner.title}>
          {banner.message}
        </Alert>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField label="Full name" required autoComplete="name" error={errors.full_name?.message} {...register('full_name')} />
        <FormField
          type="email"
          label="Email"
          required
          autoComplete="email"
          error={errors.email?.message}
          {...register('email')}
        />
        <FormField type="tel" label="Phone" autoComplete="tel" error={errors.phone?.message} {...register('phone')} />
        <FormField
          type="file"
          label="CV (PDF, max 5 MB)"
          required
          accept="application/pdf,.pdf"
          className="[&_input]:pt-1.5"
          error={errors.cv?.message}
          {...register('cv')}
        />
      </div>
      <FormField
        as="textarea"
        label="Cover letter"
        hint="Optional — tell us why you are a good fit."
        error={errors.cover_letter?.message}
        {...register('cover_letter')}
      />
      <Button type="submit" loading={mutation.isPending} className="w-full sm:w-auto">
        Submit application
      </Button>
    </form>
  );
}

export default function CareersJobPage() {
  const { slug, jobId } = useParams();
  const [applied, setApplied] = useState(null);
  const query = useQuery({ queryKey: [KEYS.publicJobs, slug, jobId], queryFn: () => publicApi.job(slug, jobId) });

  if (query.isLoading) {
    return (
      <div className="space-y-4" role="status" aria-label="Loading">
        <div className="h-8 w-2/3 animate-pulse rounded-omni bg-surface" />
        <div className="h-64 animate-pulse rounded-omni-lg bg-surface" />
      </div>
    );
  }

  if (query.isError) {
    const notFound = query.error?.status === 404;
    return (
      <>
        <BackLink slug={slug} />
        <div className="mt-4 rounded-omni-lg border border-line bg-surface">
          <EmptyState
            icon={notFound ? SearchIcon : AlertIcon}
            title={notFound ? 'This job is not available' : 'Could not load this job'}
            description={notFound ? 'It may have closed or been filled. See the other open positions.' : query.error?.message}
          />
        </div>
      </>
    );
  }

  const job = query.data;

  if (applied) {
    return (
      <div className="mx-auto max-w-xl rounded-omni-lg border border-line bg-surface p-6 text-center sm:p-10">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-success/10 text-success">
          <CheckCircleIcon className="h-8 w-8" />
        </span>
        <h1 className="mt-4 text-2xl font-semibold text-ink">Application received</h1>
        <p className="mt-2 text-muted">
          Thank you, {applied.full_name}. We have received your application for <strong className="text-ink">{job.title}</strong>.
          Our team will contact you at {applied.email}.
        </p>
        <p className="mt-2 text-sm text-muted">Reference number: #{applied.id}</p>
        <div className="mt-6">
          <BackLink slug={slug} />
        </div>
      </div>
    );
  }

  return (
    <>
      <BackLink slug={slug} />
      <article className="mt-4 rounded-omni-lg border border-line bg-surface p-5 sm:p-8">
        <h1 className="text-2xl font-semibold text-ink sm:text-3xl">{job.title}</h1>
        <p className="mt-2 text-sm text-muted">
          {job.department} · {job.headcount} opening{job.headcount === 1 ? '' : 's'} · Apply by {formatDate(job.closes_on)}
        </p>
        <div className="mt-6 whitespace-pre-line text-sm leading-relaxed text-text">{job.description}</div>
      </article>

      <section aria-labelledby="apply-heading" className="mt-6 rounded-omni-lg border border-line bg-surface p-5 sm:p-8">
        <h2 id="apply-heading" className="text-xl font-semibold text-ink">
          Apply for this job
        </h2>
        <p className="mb-5 mt-1 text-sm text-muted">Fields marked * are required.</p>
        <ApplyForm slug={slug} job={job} onApplied={setApplied} />
      </section>
    </>
  );
}
