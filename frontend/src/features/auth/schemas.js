import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

export const registerSchema = z
  .object({
    full_name: z
      .string()
      .trim()
      .min(1, "Full name is required.")
      .max(150, "Full name must be 150 characters or fewer."),
    email: z.string().trim().email("Enter a valid email address.").max(254),
    phone_number: z
      .string()
      .trim()
      .max(32, "Phone number must be 32 characters or fewer.")
      .optional()
      .or(z.literal("")),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters long."),
    confirm_password: z.string().min(1, "Please confirm your password."),
  })
  .refine((data) => data.password === data.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords do not match.",
  });

export const forgotPasswordSchema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
});

export const resetPasswordSchema = z
  .object({
    new_password: z
      .string()
      .min(8, "New password must be at least 8 characters long."),
    confirm_password: z.string().min(1, "Please confirm your new password."),
  })
  .refine((data) => data.new_password === data.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords do not match.",
  });

export const changePasswordSchema = z
  .object({
    current_password: z.string().min(1, "Current password is required."),
    new_password: z
      .string()
      .min(8, "New password must be at least 8 characters long."),
    confirm_password: z.string().min(1, "Please confirm your new password."),
  })
  .refine((data) => data.new_password === data.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords do not match.",
  });

export const profileUpdateSchema = z.object({
  full_name: z
    .string()
    .trim()
    .min(1, "Full name cannot be blank.")
    .max(150, "Full name must be 150 characters or fewer."),
  phone_number: z
    .string()
    .trim()
    .max(32, "Phone number must be 32 characters or fewer.")
    .optional()
    .or(z.literal("")),
});

export const preferencesSchema = z.object({
  language: z.string().min(1, "Language is required."),
  currency: z.string().min(1, "Currency is required."),
  country: z.string().min(1, "Country is required."),
  time_zone: z.string().min(1, "Time zone is required."),
  tax_jurisdiction: z.string().trim().max(32).optional().or(z.literal("")),
});

export const addressSchema = z.object({
  label: z
    .string()
    .trim()
    .max(60, "Label must be 60 characters or fewer.")
    .optional()
    .or(z.literal("")),
  recipient_name: z
    .string()
    .trim()
    .min(1, "Recipient name is required.")
    .max(150, "Recipient name must be 150 characters or fewer."),
  phone_number: z
    .string()
    .trim()
    .min(1, "Phone number is required.")
    .max(32, "Phone number must be 32 characters or fewer."),
  line1: z
    .string()
    .trim()
    .min(1, "Address line 1 is required.")
    .max(255, "Address line 1 must be 255 characters or fewer."),
  line2: z
    .string()
    .trim()
    .max(255, "Address line 2 must be 255 characters or fewer.")
    .optional()
    .or(z.literal("")),
  landmark: z
    .string()
    .trim()
    .max(150, "Landmark must be 150 characters or fewer.")
    .optional()
    .or(z.literal("")),
  city: z
    .string()
    .trim()
    .min(1, "City is required.")
    .max(100, "City must be 100 characters or fewer."),
  state: z
    .string()
    .trim()
    .min(1, "State is required.")
    .max(100, "State must be 100 characters or fewer."),
  postal_code: z
    .string()
    .trim()
    .min(1, "Postal code is required.")
    .max(32, "Postal code must be 32 characters or fewer."),
  country: z.string().trim().min(2).max(8),
  is_default_shipping: z.boolean().default(false),
  is_default_billing: z.boolean().default(false),
});

export const vendorRegisterSchema = z
  .object({
    full_name: z
      .string()
      .trim()
      .min(1, "Full name is required.")
      .max(150, "Full name must be 150 characters or fewer."),
    email: z.string().trim().email("Enter a valid email address.").max(254),
    phone_number: z
      .string()
      .trim()
      .max(32, "Phone number must be 32 characters or fewer.")
      .optional()
      .or(z.literal("")),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters long."),
    confirm_password: z.string().min(1, "Please confirm your password."),
    legal_name: z.string().trim().min(1, "Legal business name is required.").max(200),
    store_name: z.string().trim().min(1, "Store / display name is required.").max(200),
    desired_slug: z
      .string()
      .trim()
      .max(200)
      .regex(/^[a-z0-9-]*$/, "Slug may contain only lowercase letters, numbers, and hyphens.")
      .optional()
      .or(z.literal("")),
    business_type: z.enum([
      "individual",
      "sole_proprietorship",
      "partnership",
      "llp",
      "private_limited",
      "public_limited",
      "other",
    ]),
    registration_number: z.string().trim().max(100).optional().or(z.literal("")),
    applicant_designation: z
      .string()
      .trim()
      .min(1, "Applicant designation is required.")
      .max(120),
    business_email: z.string().trim().email("Enter a valid business email.").max(254),
    business_phone: z.string().trim().min(1, "Business phone is required.").max(32),
    address_line: z.string().trim().min(1, "Business address is required."),
    city: z.string().trim().min(1, "City is required.").max(100),
    state: z.string().trim().min(1, "State is required.").max(100),
    postal_code: z.string().trim().min(1, "Postal code is required.").max(32),
    country: z.string().trim().min(1, "Country is required.").max(100),
    business_description: z.string().trim().optional().or(z.literal("")),
  })
  .refine((data) => data.password === data.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords do not match.",
  });
