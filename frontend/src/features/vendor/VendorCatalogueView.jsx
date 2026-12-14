"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ImagePlus,
  Layers,
  Pencil,
  Plus,
  Search,
  Send,
  Trash2,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Checkbox } from "@/components/ui/Checkbox";
import { Dialog } from "@/components/ui/Dialog";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { PageHeader } from "@/components/ui/PageHeader";
import { Select } from "@/components/ui/Select";
import { EmptyState, ErrorState, PageLoadingState } from "@/components/ui/StateViews";
import { Textarea } from "@/components/ui/Textarea";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/features/auth/AuthProvider";
import { getErrorMessage } from "@/lib/apiClient";
import { fetchBrands, fetchCategories } from "@/lib/catalogApi";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatStatusLabel, resolveMediaUrl } from "@/lib/utils";
import {
  addVendorProposalVariant,
  archiveVendorOffer,
  createVendorOffer,
  createVendorProposal,
  deleteVendorProposalMedia,
  fetchVendorOffers,
  fetchVendorProposals,
  searchCanonicalProductsForVendor,
  submitVendorProposal,
  updateVendorOffer,
  updateVendorProposal,
  uploadVendorProposalMedia,
} from "@/lib/vendorApi";

function flattenCategories(nodes, prefix = "") {
  if (!Array.isArray(nodes)) return [];
  const flat = [];
  for (const node of nodes) {
    const label = prefix ? `${prefix} / ${node.name}` : node.name;
    flat.push({
      public_id: node.public_id,
      slug: node.slug,
      label,
      allows_products: Boolean(node.allows_products),
    });
    if (Array.isArray(node.children) && node.children.length > 0) {
      flat.push(...flattenCategories(node.children, label));
    }
  }
  return flat;
}

function offerStatusVariant(status) {
  if (status === "active") return "success";
  if (status === "paused") return "warning";
  if (status === "archived") return "neutral";
  return "info";
}

function moderationVariant(status) {
  if (status === "approved" || status === "published") return "success";
  if (status === "pending_review" || status === "submitted" || status === "under_review") {
    return "info";
  }
  if (status === "changes_requested" || status === "suspended") return "warning";
  if (status === "rejected") return "danger";
  return "neutral";
}

/**
 * Vendor catalogue workspace (`/vendor/catalogue`) preserving R-07 canonical product
 * vs commercial VendorOffer separation and P-04 vendor product proposals.
 */
export function VendorCatalogueView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { activeVendorId, hasVendorPermission } = useAuth();
  const canManageOffers = hasVendorPermission("vendor.products.manage");

  const [tab, setTab] = useState("offers");
  const [offerQuery, setOfferQuery] = useState("");
  const [offerStatus, setOfferStatus] = useState("");
  const [offerPage, setOfferPage] = useState(1);

  const [canonicalQuery, setCanonicalQuery] = useState("");
  const [canonicalGtin, setCanonicalGtin] = useState("");

  const [proposalStatus, setProposalStatus] = useState("");

  // Attach Offer Modal state
  const [attachTarget, setAttachTarget] = useState(null);
  const [offerForm, setOfferForm] = useState({
    vendor_sku: "",
    price: "",
    compare_at_price: "",
    handling_time_days: "2",
    min_order_qty: "1",
    max_order_qty: "",
    status: "active",
    initial_quantity: "10",
    low_stock_threshold: "5",
  });

  // Edit Offer Modal state
  const [editingOffer, setEditingOffer] = useState(null);

  // Proposal Modal state
  const [proposalModalOpen, setProposalModalOpen] = useState(false);
  const [editingProposal, setEditingProposal] = useState(null);
  const [proposalForm, setProposalForm] = useState({
    category_public_id: "",
    brand_public_id: "",
    slug: "",
    title_en: "",
    short_description_en: "",
    description_en: "",
    gtin: "",
    mpn: "",
    specifications_json: "{}",
  });

  // Proposal Variant Modal state
  const [variantTarget, setVariantTarget] = useState(null);
  const [variantForm, setVariantForm] = useState({
    sku_code: "",
    title_suffix_en: "",
    variant_attributes_json: "{}",
    gtin: "",
    mpn: "",
    is_default: false,
  });

  // Proposal Media Modal state
  const [mediaTarget, setMediaTarget] = useState(null);
  const [mediaFile, setMediaFile] = useState(null);
  const [mediaAlt, setMediaAlt] = useState("");
  const [mediaPrimary, setMediaPrimary] = useState(false);
  const [mediaOrder, setMediaOrder] = useState("0");

  // Submit proposal modal
  const [submitTarget, setSubmitTarget] = useState(null);
  const [submitNote, setSubmitNote] = useState("");

  const categoriesQuery = useQuery({
    queryKey: [...queryKeys.catalog, "categories-tree"],
    queryFn: ({ signal }) => fetchCategories({ signal }),
  });

  const brandsQuery = useQuery({
    queryKey: [...queryKeys.catalog, "brands-list"],
    queryFn: ({ signal }) => fetchBrands({ signal }),
  });

  const flatCategories = flattenCategories(
    Array.isArray(categoriesQuery.data?.results)
      ? categoriesQuery.data.results
      : categoriesQuery.data || [],
  );
  const brands = Array.isArray(brandsQuery.data?.results)
    ? brandsQuery.data.results
    : Array.isArray(brandsQuery.data)
      ? brandsQuery.data
      : [];

  const offersQuery = useQuery({
    queryKey: [
      ...queryKeys.vendor(activeVendorId),
      "offers",
      { q: offerQuery, status: offerStatus, page: offerPage },
    ],
    queryFn: ({ signal }) =>
      fetchVendorOffers(
        activeVendorId,
        {
          q: offerQuery.trim() || undefined,
          status: offerStatus || undefined,
          page: offerPage,
        },
        { signal },
      ),
    enabled: Boolean(activeVendorId && tab === "offers"),
  });

  const canonicalSearchQuery = useQuery({
    queryKey: [
      ...queryKeys.vendor(activeVendorId),
      "canonical-search",
      { q: canonicalQuery, gtin: canonicalGtin },
    ],
    queryFn: ({ signal }) =>
      searchCanonicalProductsForVendor(
        activeVendorId,
        {
          q: canonicalQuery.trim() || undefined,
          gtin: canonicalGtin.trim() || undefined,
        },
        { signal },
      ),
    enabled: Boolean(
      activeVendorId &&
        tab === "canonical" &&
        (canonicalQuery.trim().length > 0 || canonicalGtin.trim().length > 0),
    ),
  });

  const proposalsQuery = useQuery({
    queryKey: [...queryKeys.vendor(activeVendorId), "proposals", { status: proposalStatus }],
    queryFn: ({ signal }) =>
      fetchVendorProposals(
        activeVendorId,
        { status: proposalStatus || undefined },
        { signal },
      ),
    enabled: Boolean(activeVendorId && tab === "proposals"),
  });

  const createOfferMutation = useMutation({
    mutationFn: () =>
      createVendorOffer(activeVendorId, {
        product_variant_public_id: attachTarget.variant.public_id,
        vendor_sku: offerForm.vendor_sku.trim(),
        price: offerForm.price,
        compare_at_price: offerForm.compare_at_price ? offerForm.compare_at_price : null,
        handling_time_days: Number(offerForm.handling_time_days || 2),
        min_order_qty: Number(offerForm.min_order_qty || 1),
        max_order_qty: offerForm.max_order_qty ? Number(offerForm.max_order_qty) : null,
        status: offerForm.status,
        initial_quantity: Number(offerForm.initial_quantity || 0),
        low_stock_threshold: Number(offerForm.low_stock_threshold || 5),
      }),
    onSuccess: () => {
      setAttachTarget(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Commercial offer created" });
      setTab("offers");
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not create offer",
        description: getErrorMessage(err),
      });
    },
  });

  const updateOfferMutation = useMutation({
    mutationFn: () =>
      updateVendorOffer(activeVendorId, editingOffer.public_id, {
        vendor_sku: offerForm.vendor_sku.trim(),
        price: offerForm.price,
        compare_at_price: offerForm.compare_at_price ? offerForm.compare_at_price : null,
        handling_time_days: Number(offerForm.handling_time_days || 2),
        min_order_qty: Number(offerForm.min_order_qty || 1),
        max_order_qty: offerForm.max_order_qty ? Number(offerForm.max_order_qty) : null,
        status: offerForm.status,
      }),
    onSuccess: () => {
      setEditingOffer(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Offer updated" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Offer update failed",
        description: getErrorMessage(err),
      });
    },
  });

  const archiveOfferMutation = useMutation({
    mutationFn: (offerUuid) => archiveVendorOffer(activeVendorId, offerUuid),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Offer archived" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not archive offer",
        description: getErrorMessage(err),
      });
    },
  });

  const saveProposalMutation = useMutation({
    mutationFn: () => {
      let specs = {};
      try {
        specs = proposalForm.specifications_json.trim()
          ? JSON.parse(proposalForm.specifications_json)
          : {};
      } catch {
        throw new Error("Specifications must be valid JSON (e.g. {\"brand_series\":\"Pro\"}).");
      }
      const payload = {
        category_public_id: proposalForm.category_public_id,
        brand_public_id: proposalForm.brand_public_id || null,
        slug: proposalForm.slug.trim() || undefined,
        title: { en: proposalForm.title_en.trim() },
        short_description: proposalForm.short_description_en.trim()
          ? { en: proposalForm.short_description_en.trim() }
          : undefined,
        description: proposalForm.description_en.trim()
          ? { en: proposalForm.description_en.trim() }
          : undefined,
        gtin: proposalForm.gtin.trim(),
        mpn: proposalForm.mpn.trim(),
        specifications: specs,
      };
      if (editingProposal) {
        return updateVendorProposal(activeVendorId, editingProposal.public_id, payload);
      }
      return createVendorProposal(activeVendorId, payload);
    },
    onSuccess: () => {
      setProposalModalOpen(false);
      setEditingProposal(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({
        variant: "success",
        title: editingProposal ? "Proposal updated" : "Product proposal drafted",
      });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not save product proposal",
        description: err instanceof Error && !err.status ? err.message : getErrorMessage(err),
      });
    },
  });

  const addVariantMutation = useMutation({
    mutationFn: () => {
      let attrs = {};
      try {
        attrs = variantForm.variant_attributes_json.trim()
          ? JSON.parse(variantForm.variant_attributes_json)
          : {};
      } catch {
        throw new Error("Variant attributes must be valid JSON (e.g. {\"color\":\"Black\"}).");
      }
      return addVendorProposalVariant(activeVendorId, variantTarget.public_id, {
        sku_code: variantForm.sku_code.trim() || undefined,
        title_suffix: variantForm.title_suffix_en.trim()
          ? { en: variantForm.title_suffix_en.trim() }
          : undefined,
        variant_attributes: attrs,
        gtin: variantForm.gtin.trim(),
        mpn: variantForm.mpn.trim(),
        is_default: variantForm.is_default,
      });
    },
    onSuccess: () => {
      setVariantTarget(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Variant added to proposal" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Variant creation failed",
        description: err instanceof Error && !err.status ? err.message : getErrorMessage(err),
      });
    },
  });

  const uploadMediaMutation = useMutation({
    mutationFn: () => {
      if (!mediaFile) {
        throw new Error("Choose an image file to upload.");
      }
      const fd = new FormData();
      fd.append("image", mediaFile);
      if (mediaAlt.trim()) {
        fd.append("alt_text", JSON.stringify({ en: mediaAlt.trim() }));
      }
      fd.append("display_order", String(Number(mediaOrder || 0)));
      fd.append("is_primary", mediaPrimary ? "true" : "false");
      return uploadVendorProposalMedia(activeVendorId, mediaTarget.public_id, fd);
    },
    onSuccess: (created) => {
      setMediaFile(null);
      setMediaAlt("");
      setMediaPrimary(false);
      setMediaOrder("0");
      setMediaTarget((prev) =>
        prev
          ? { ...prev, media: [...(prev.media || []), created] }
          : prev,
      );
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Image uploaded" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Image upload failed",
        description: err instanceof Error && !err.status ? err.message : getErrorMessage(err),
      });
    },
  });

  const deleteMediaMutation = useMutation({
    mutationFn: ({ productUuid, mediaUuid }) =>
      deleteVendorProposalMedia(activeVendorId, productUuid, mediaUuid),
    onSuccess: (_, { mediaUuid }) => {
      setMediaTarget((prev) =>
        prev
          ? { ...prev, media: (prev.media || []).filter((m) => m.public_id !== mediaUuid) }
          : prev,
      );
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Media removed" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Could not delete media",
        description: getErrorMessage(err),
      });
    },
  });

  const submitProposalMutation = useMutation({
    mutationFn: () =>
      submitVendorProposal(activeVendorId, submitTarget.public_id, submitNote.trim()),
    onSuccess: () => {
      setSubmitTarget(null);
      setSubmitNote("");
      queryClient.invalidateQueries({ queryKey: queryKeys.vendor(activeVendorId) });
      toast({ variant: "success", title: "Proposal submitted for moderation" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Submission failed",
        description: getErrorMessage(err),
      });
    },
  });

  function openAttachModal(product, variant) {
    setAttachTarget({ product, variant });
    setOfferForm({
      vendor_sku: "",
      price: "",
      compare_at_price: "",
      handling_time_days: "2",
      min_order_qty: "1",
      max_order_qty: "",
      status: "active",
      initial_quantity: "10",
      low_stock_threshold: "5",
    });
  }

  function openEditOfferModal(offer) {
    setEditingOffer(offer);
    setOfferForm({
      vendor_sku: offer.vendor_sku || "",
      price: offer.price || "",
      compare_at_price: offer.compare_at_price || "",
      handling_time_days: String(offer.handling_time_days ?? 2),
      min_order_qty: String(offer.min_order_qty ?? 1),
      max_order_qty: offer.max_order_qty ? String(offer.max_order_qty) : "",
      status: offer.status || "active",
      initial_quantity: "0",
      low_stock_threshold: "5",
    });
  }

  function openNewProposalModal() {
    setEditingProposal(null);
    const defaultCat = flatCategories.find((c) => c.allows_products) || flatCategories[0];
    setProposalForm({
      category_public_id: defaultCat?.public_id || "",
      brand_public_id: "",
      slug: "",
      title_en: "",
      short_description_en: "",
      description_en: "",
      gtin: "",
      mpn: "",
      specifications_json: "{}",
    });
    setProposalModalOpen(true);
  }

  function openEditProposalModal(proposal) {
    setEditingProposal(proposal);
    setProposalForm({
      category_public_id: proposal.category_public_id || "",
      brand_public_id: proposal.brand_public_id || "",
      slug: proposal.slug || "",
      title_en:
        typeof proposal.title === "object" ? proposal.title?.en || "" : proposal.title || "",
      short_description_en:
        typeof proposal.short_description === "object"
          ? proposal.short_description?.en || ""
          : proposal.short_description || "",
      description_en:
        typeof proposal.description === "object"
          ? proposal.description?.en || ""
          : proposal.description || "",
      gtin: proposal.gtin || "",
      mpn: proposal.mpn || "",
      specifications_json: JSON.stringify(proposal.specifications || {}, null, 2),
    });
    setProposalModalOpen(true);
  }

  const offers = Array.isArray(offersQuery.data?.results) ? offersQuery.data.results : [];
  const canonicalMatches = Array.isArray(canonicalSearchQuery.data?.results)
    ? canonicalSearchQuery.data.results
    : Array.isArray(canonicalSearchQuery.data)
      ? canonicalSearchQuery.data
      : [];
  const proposals = Array.isArray(proposalsQuery.data?.results)
    ? proposalsQuery.data.results
    : Array.isArray(proposalsQuery.data)
      ? proposalsQuery.data
      : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Catalogue & Offers (R-07 / P-04)"
        title="Catalogue & Commercial Offers"
        description="Attach independent offers to approved canonical products or propose new products for ClickBuy moderation."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button
              variant={tab === "offers" ? "primary" : "outline"}
              size="sm"
              onClick={() => setTab("offers")}
            >
              My Offers
            </Button>
            {canManageOffers ? (
              <Button
                variant={tab === "canonical" ? "primary" : "outline"}
                size="sm"
                onClick={() => setTab("canonical")}
              >
                <Search className="h-4 w-4" aria-hidden="true" />
                Add from Canonical Catalogue
              </Button>
            ) : null}
            <Button
              variant={tab === "proposals" ? "primary" : "outline"}
              size="sm"
              onClick={() => setTab("proposals")}
            >
              <Layers className="h-4 w-4" aria-hidden="true" />
              Product Proposals
            </Button>
          </div>
        }
      />

      {tab === "offers" ? (
        <>
          <Card>
            <CardContent className="grid gap-3 py-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <Input
                  value={offerQuery}
                  onChange={(e) => {
                    setOfferQuery(e.target.value);
                    setOfferPage(1);
                  }}
                  placeholder="Search by vendor SKU or product title..."
                  aria-label="Search vendor offers"
                />
              </div>
              <Select
                value={offerStatus}
                onChange={(e) => {
                  setOfferStatus(e.target.value);
                  setOfferPage(1);
                }}
                aria-label="Filter offers by status"
              >
                <option value="">All offer statuses</option>
                <option value="active">Active</option>
                <option value="draft">Draft</option>
                <option value="paused">Paused</option>
                <option value="archived">Archived</option>
              </Select>
            </CardContent>
          </Card>

          {offersQuery.isLoading ? (
            <PageLoadingState label="Loading vendor offers..." />
          ) : offersQuery.isError ? (
            <ErrorState
              title="Unable to load offers"
              message={getErrorMessage(offersQuery.error)}
              onRetry={() => offersQuery.refetch()}
            />
          ) : offers.length === 0 ? (
            <EmptyState
              title="No commercial offers found"
              description="Search the canonical product catalogue to attach your first vendor offer, or propose a new product."
              action={
                canManageOffers ? (
                  <Button onClick={() => setTab("canonical")}>
                    Browse Canonical Catalogue
                  </Button>
                ) : null
              }
            />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Commercial Offers ({offersQuery.data?.count ?? offers.length})</CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                    <tr>
                      <th className="px-4 py-3">Product / Variant</th>
                      <th className="px-4 py-3">Vendor SKU</th>
                      <th className="px-4 py-3">Price</th>
                      <th className="px-4 py-3">Available</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Moderation</th>
                      {canManageOffers ? (
                        <th className="px-4 py-3 text-right">Actions</th>
                      ) : null}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {offers.map((offer) => (
                      <tr key={offer.public_id} className="hover:bg-surface-subtle/50">
                        <td className="px-4 py-3">
                          <div className="font-medium text-fg">{offer.product_title}</div>
                          <div className="text-xs text-fg-muted">
                            {offer.variant_attributes &&
                            Object.keys(offer.variant_attributes).length > 0
                              ? Object.entries(offer.variant_attributes)
                                  .map(([k, v]) => `${k}: ${v}`)
                                  .join(", ")
                              : "Default variant"}
                          </div>
                        </td>
                        <td className="px-4 py-3 font-mono text-xs">{offer.vendor_sku}</td>
                        <td className="px-4 py-3">
                          <div className="font-medium text-fg">
                            {formatCurrency(offer.price, offer.currency)}
                          </div>
                          {offer.compare_at_price ? (
                            <div className="text-xs text-fg-muted line-through">
                              {formatCurrency(offer.compare_at_price, offer.currency)}
                            </div>
                          ) : null}
                        </td>
                        <td className="px-4 py-3">
                          <span className="font-semibold text-fg">
                            {offer.available_quantity}
                          </span>
                          <div className="text-xs text-fg-muted">
                            Min {offer.min_order_qty}
                            {offer.max_order_qty ? ` · Max ${offer.max_order_qty}` : ""}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={offerStatusVariant(offer.status)}>
                            {formatStatusLabel(offer.status)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={moderationVariant(offer.moderation_status)}>
                            {formatStatusLabel(offer.moderation_status)}
                          </Badge>
                        </td>
                        {canManageOffers ? (
                          <td className="px-4 py-3 text-right">
                            <div className="flex justify-end gap-1.5">
                              <Button
                                size="xs"
                                variant="outline"
                                onClick={() => openEditOfferModal(offer)}
                              >
                                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                                Edit
                              </Button>
                              {offer.status !== "archived" ? (
                                <Button
                                  size="xs"
                                  variant="ghost"
                                  disabled={archiveOfferMutation.isPending}
                                  onClick={() => archiveOfferMutation.mutate(offer.public_id)}
                                >
                                  <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                                  Archive
                                </Button>
                              ) : null}
                            </div>
                          </td>
                        ) : null}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </>
      ) : null}

      {tab === "canonical" ? (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Search Canonical Products Before Proposing</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2">
              <FormField label="Search Title / Keyword" htmlFor="canon-q">
                <Input
                  id="canon-q"
                  value={canonicalQuery}
                  onChange={(e) => setCanonicalQuery(e.target.value)}
                  placeholder="e.g. Wireless Headphones, Cotton Shirt..."
                />
              </FormField>
              <FormField label="GTIN / Barcode" htmlFor="canon-gtin">
                <Input
                  id="canon-gtin"
                  value={canonicalGtin}
                  onChange={(e) => setCanonicalGtin(e.target.value)}
                  placeholder="Optional exact GTIN"
                />
              </FormField>
            </CardContent>
          </Card>

          {!canonicalQuery.trim() && !canonicalGtin.trim() ? (
            <EmptyState
              title="Enter a product title or GTIN"
              description="Search existing approved canonical products first to attach an offer directly without waiting for new-product moderation."
            />
          ) : canonicalSearchQuery.isLoading ? (
            <PageLoadingState label="Searching canonical catalogue..." />
          ) : canonicalSearchQuery.isError ? (
            <ErrorState
              title="Canonical search failed"
              message={getErrorMessage(canonicalSearchQuery.error)}
            />
          ) : canonicalMatches.length === 0 ? (
            <EmptyState
              title="No matching canonical product"
              description="You can draft a new canonical product proposal for platform moderation."
              action={
                <Button
                  onClick={() => {
                    setTab("proposals");
                    openNewProposalModal();
                  }}
                >
                  Propose New Product
                </Button>
              }
            />
          ) : (
            <div className="space-y-3">
              {canonicalMatches.map((prod) => (
                <Card key={prod.public_id}>
                  <CardContent className="space-y-3 py-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="font-semibold text-fg">{prod.title}</h3>
                        <p className="text-xs text-fg-muted">
                          Category: {prod.category_name || prod.category_slug}
                          {prod.brand_name ? ` · Brand: ${prod.brand_name}` : ""}
                          {prod.gtin ? ` · GTIN: ${prod.gtin}` : ""}
                        </p>
                      </div>
                      <Badge variant="success">Canonical Approved</Badge>
                    </div>
                    <div className="space-y-2 border-t border-border pt-3">
                      <p className="text-xs font-semibold uppercase tracking-wide text-fg-muted">
                        Purchasable Variants
                      </p>
                      {Array.isArray(prod.variants) && prod.variants.length > 0 ? (
                        <div className="grid gap-2 sm:grid-cols-2">
                          {prod.variants.map((variant) => (
                            <div
                              key={variant.public_id}
                              className="flex items-center justify-between gap-2 rounded-md border border-border px-3 py-2 text-xs"
                            >
                              <div>
                                <div className="font-medium text-fg">
                                  {variant.title_suffix || variant.sku_code || "Default Variant"}
                                </div>
                                <div className="text-fg-muted">
                                  {Object.entries(variant.variant_attributes || {})
                                    .map(([k, v]) => `${k}: ${v}`)
                                    .join(", ") || "No variant axes"}
                                </div>
                              </div>
                              <Button
                                size="xs"
                                variant="primary"
                                onClick={() => openAttachModal(prod, variant)}
                              >
                                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                Create Offer
                              </Button>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-xs text-fg-muted">No active variants listed.</p>
                      )}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {tab === "proposals" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Select
              value={proposalStatus}
              onChange={(e) => setProposalStatus(e.target.value)}
              className="w-56"
              aria-label="Filter proposals by moderation status"
            >
              <option value="">All proposal statuses</option>
              <option value="draft">Draft</option>
              <option value="pending_review">Pending Review</option>
              <option value="changes_requested">Changes Requested</option>
              <option value="published">Published</option>
              <option value="rejected">Rejected</option>
            </Select>
            {canManageOffers ? (
              <Button size="sm" onClick={openNewProposalModal}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                New Product Proposal
              </Button>
            ) : null}
          </div>

          {proposalsQuery.isLoading ? (
            <PageLoadingState label="Loading product proposals..." />
          ) : proposalsQuery.isError ? (
            <ErrorState
              title="Unable to load proposals"
              message={getErrorMessage(proposalsQuery.error)}
              onRetry={() => proposalsQuery.refetch()}
            />
          ) : proposals.length === 0 ? (
            <EmptyState
              title="No product proposals yet"
              description="Only propose new products if they do not already exist in the canonical ClickBuy catalogue."
              action={
                canManageOffers ? (
                  <Button onClick={openNewProposalModal}>Draft Product Proposal</Button>
                ) : null
              }
            />
          ) : (
            <div className="space-y-3">
              {proposals.map((prop) => {
                const editable =
                  canManageOffers &&
                  ["draft", "changes_requested"].includes(prop.moderation_status);
                const titleText =
                  typeof prop.title === "object" ? prop.title?.en || prop.slug : prop.title;
                return (
                  <Card key={prop.public_id}>
                    <CardContent className="space-y-3 py-4">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2">
                            <h3 className="font-semibold text-fg">{titleText}</h3>
                            <Badge variant={moderationVariant(prop.moderation_status)}>
                              {formatStatusLabel(prop.moderation_status)}
                            </Badge>
                          </div>
                          <p className="mt-1 text-xs text-fg-muted">
                            Slug: <span className="font-mono">{prop.slug}</span> · Category:{" "}
                            {prop.category_slug} · Variants: {prop.variants?.length ?? 0} · Media:{" "}
                            {prop.media?.length ?? 0}
                          </p>
                          {prop.rejection_reason ? (
                            <p className="mt-1 text-xs text-danger">
                              Moderation feedback: {prop.rejection_reason}
                            </p>
                          ) : null}
                        </div>
                        {editable ? (
                          <div className="flex flex-wrap gap-1.5">
                            <Button
                              size="xs"
                              variant="outline"
                              onClick={() => openEditProposalModal(prop)}
                            >
                              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                              Edit
                            </Button>
                            <Button
                              size="xs"
                              variant="outline"
                              onClick={() => {
                                setVariantTarget(prop);
                                setVariantForm({
                                  sku_code: "",
                                  title_suffix_en: "",
                                  variant_attributes_json: "{}",
                                  gtin: "",
                                  mpn: "",
                                  is_default: (prop.variants?.length ?? 0) === 0,
                                });
                              }}
                            >
                              + Variant
                            </Button>
                            <Button
                              size="xs"
                              variant="outline"
                              onClick={() => setMediaTarget(prop)}
                            >
                              <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                              Media ({prop.media?.length ?? 0})
                            </Button>
                            <Button
                              size="xs"
                              variant="primary"
                              onClick={() => {
                                setSubmitTarget(prop);
                                setSubmitNote("");
                              }}
                            >
                              <Send className="h-3.5 w-3.5" aria-hidden="true" />
                              Submit
                            </Button>
                          </div>
                        ) : null}
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      ) : null}

      {/* Attach / Edit Offer Dialog */}
      <Dialog
        open={Boolean(attachTarget || editingOffer)}
        onClose={() => {
          setAttachTarget(null);
          setEditingOffer(null);
        }}
        title={
          editingOffer
            ? `Edit Offer · ${editingOffer.vendor_sku}`
            : `Create Offer · ${attachTarget?.product?.title || ""}`
        }
        description="Commercial pricing and stock belong strictly to your vendor offer (R-07)."
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              onClick={() => {
                setAttachTarget(null);
                setEditingOffer(null);
              }}
            >
              Cancel
            </Button>
            <Button
              loading={createOfferMutation.isPending || updateOfferMutation.isPending}
              onClick={() =>
                editingOffer ? updateOfferMutation.mutate() : createOfferMutation.mutate()
              }
            >
              {editingOffer ? "Save Offer" : "Publish Offer"}
            </Button>
          </div>
        }
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <FormField label="Vendor SKU" htmlFor="offer-sku" required>
            <Input
              id="offer-sku"
              value={offerForm.vendor_sku}
              onChange={(e) => setOfferForm((f) => ({ ...f, vendor_sku: e.target.value }))}
            />
          </FormField>
          <FormField label="Status" htmlFor="offer-status">
            <Select
              id="offer-status"
              value={offerForm.status}
              onChange={(e) => setOfferForm((f) => ({ ...f, status: e.target.value }))}
            >
              <option value="active">Active</option>
              <option value="draft">Draft</option>
              <option value="paused">Paused</option>
            </Select>
          </FormField>
          <FormField label="Price (INR)" htmlFor="offer-price" required>
            <Input
              id="offer-price"
              type="number"
              min="0.01"
              step="0.01"
              value={offerForm.price}
              onChange={(e) => setOfferForm((f) => ({ ...f, price: e.target.value }))}
            />
          </FormField>
          <FormField label="Compare-at Price" htmlFor="offer-compare">
            <Input
              id="offer-compare"
              type="number"
              min="0.01"
              step="0.01"
              value={offerForm.compare_at_price}
              onChange={(e) =>
                setOfferForm((f) => ({ ...f, compare_at_price: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Min Order Qty" htmlFor="offer-min">
            <Input
              id="offer-min"
              type="number"
              min="1"
              value={offerForm.min_order_qty}
              onChange={(e) =>
                setOfferForm((f) => ({ ...f, min_order_qty: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Max Order Qty" htmlFor="offer-max">
            <Input
              id="offer-max"
              type="number"
              min="1"
              value={offerForm.max_order_qty}
              onChange={(e) =>
                setOfferForm((f) => ({ ...f, max_order_qty: e.target.value }))
              }
              placeholder="Optional"
            />
          </FormField>
          <FormField label="Handling Days" htmlFor="offer-handling">
            <Input
              id="offer-handling"
              type="number"
              min="0"
              value={offerForm.handling_time_days}
              onChange={(e) =>
                setOfferForm((f) => ({ ...f, handling_time_days: e.target.value }))
              }
            />
          </FormField>
          {!editingOffer ? (
            <>
              <FormField label="Initial Quantity" htmlFor="offer-init-qty">
                <Input
                  id="offer-init-qty"
                  type="number"
                  min="0"
                  value={offerForm.initial_quantity}
                  onChange={(e) =>
                    setOfferForm((f) => ({ ...f, initial_quantity: e.target.value }))
                  }
                />
              </FormField>
              <FormField label="Low-Stock Threshold" htmlFor="offer-threshold">
                <Input
                  id="offer-threshold"
                  type="number"
                  min="0"
                  value={offerForm.low_stock_threshold}
                  onChange={(e) =>
                    setOfferForm((f) => ({ ...f, low_stock_threshold: e.target.value }))
                  }
                />
              </FormField>
            </>
          ) : null}
        </div>
      </Dialog>

      {/* Proposal Create / Edit Dialog */}
      <Dialog
        open={proposalModalOpen}
        onClose={() => {
          setProposalModalOpen(false);
          setEditingProposal(null);
        }}
        title={editingProposal ? "Edit Product Proposal" : "Draft New Product Proposal"}
        className="max-w-2xl"
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              onClick={() => {
                setProposalModalOpen(false);
                setEditingProposal(null);
              }}
            >
              Cancel
            </Button>
            <Button
              loading={saveProposalMutation.isPending}
              onClick={() => saveProposalMutation.mutate()}
            >
              Save Draft
            </Button>
          </div>
        }
      >
        <div className="grid max-h-[65vh] gap-3 overflow-y-auto pr-1 sm:grid-cols-2">
          <FormField label="Category" htmlFor="prop-cat" required>
            <Select
              id="prop-cat"
              value={proposalForm.category_public_id}
              onChange={(e) =>
                setProposalForm((f) => ({ ...f, category_public_id: e.target.value }))
              }
            >
              <option value="">Select leaf category...</option>
              {flatCategories.map((c) => (
                <option key={c.public_id} value={c.public_id} disabled={!c.allows_products}>
                  {c.label}
                  {!c.allows_products ? " (container)" : ""}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Brand" htmlFor="prop-brand">
            <Select
              id="prop-brand"
              value={proposalForm.brand_public_id}
              onChange={(e) =>
                setProposalForm((f) => ({ ...f, brand_public_id: e.target.value }))
              }
            >
              <option value="">Unbranded / Generic</option>
              {brands.map((b) => (
                <option key={b.public_id} value={b.public_id}>
                  {b.name}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Product Title (English)" htmlFor="prop-title" required>
            <Input
              id="prop-title"
              value={proposalForm.title_en}
              onChange={(e) => setProposalForm((f) => ({ ...f, title_en: e.target.value }))}
            />
          </FormField>
          <FormField label="URL Slug (optional)" htmlFor="prop-slug">
            <Input
              id="prop-slug"
              value={proposalForm.slug}
              onChange={(e) => setProposalForm((f) => ({ ...f, slug: e.target.value }))}
              placeholder="auto-generated-if-empty"
            />
          </FormField>
          <FormField label="GTIN" htmlFor="prop-gtin">
            <Input
              id="prop-gtin"
              value={proposalForm.gtin}
              onChange={(e) => setProposalForm((f) => ({ ...f, gtin: e.target.value }))}
            />
          </FormField>
          <FormField label="MPN" htmlFor="prop-mpn">
            <Input
              id="prop-mpn"
              value={proposalForm.mpn}
              onChange={(e) => setProposalForm((f) => ({ ...f, mpn: e.target.value }))}
            />
          </FormField>
          <FormField label="Short Description" htmlFor="prop-short" className="sm:col-span-2">
            <Input
              id="prop-short"
              value={proposalForm.short_description_en}
              onChange={(e) =>
                setProposalForm((f) => ({ ...f, short_description_en: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Description" htmlFor="prop-desc" className="sm:col-span-2">
            <Textarea
              id="prop-desc"
              rows={3}
              value={proposalForm.description_en}
              onChange={(e) =>
                setProposalForm((f) => ({ ...f, description_en: e.target.value }))
              }
            />
          </FormField>
          <FormField label="Specifications (JSON)" htmlFor="prop-specs" className="sm:col-span-2">
            <Textarea
              id="prop-specs"
              rows={3}
              className="font-mono text-xs"
              value={proposalForm.specifications_json}
              onChange={(e) =>
                setProposalForm((f) => ({ ...f, specifications_json: e.target.value }))
              }
            />
          </FormField>
        </div>
      </Dialog>

      {/* Add Variant Dialog */}
      <Dialog
        open={Boolean(variantTarget)}
        onClose={() => setVariantTarget(null)}
        title="Add Variant to Proposal"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setVariantTarget(null)}>
              Cancel
            </Button>
            <Button
              loading={addVariantMutation.isPending}
              onClick={() => addVariantMutation.mutate()}
            >
              Add Variant
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Canonical SKU Code" htmlFor="var-sku">
            <Input
              id="var-sku"
              value={variantForm.sku_code}
              onChange={(e) => setVariantForm((f) => ({ ...f, sku_code: e.target.value }))}
            />
          </FormField>
          <FormField label="Title Suffix (English)" htmlFor="var-suffix">
            <Input
              id="var-suffix"
              value={variantForm.title_suffix_en}
              onChange={(e) =>
                setVariantForm((f) => ({ ...f, title_suffix_en: e.target.value }))
              }
              placeholder="e.g. Midnight Black / 128GB"
            />
          </FormField>
          <FormField label="Variant Attributes (JSON)" htmlFor="var-attrs">
            <Textarea
              id="var-attrs"
              rows={3}
              className="font-mono text-xs"
              value={variantForm.variant_attributes_json}
              onChange={(e) =>
                setVariantForm((f) => ({ ...f, variant_attributes_json: e.target.value }))
              }
            />
          </FormField>
          <Checkbox
            id="var-default"
            label="Set as default variant"
            checked={variantForm.is_default}
            onChange={(e) => setVariantForm((f) => ({ ...f, is_default: e.target.checked }))}
          />
        </div>
      </Dialog>

      {/* Proposal Media Upload / Gallery Dialog */}
      <Dialog
        open={Boolean(mediaTarget)}
        onClose={() => setMediaTarget(null)}
        title="Manage Proposal Images"
        className="max-w-xl"
      >
        <div className="space-y-4">
          {Array.isArray(mediaTarget?.media) && mediaTarget.media.length > 0 ? (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              {mediaTarget.media.map((m) => (
                <div
                  key={m.public_id}
                  className="overflow-hidden rounded-md border border-border bg-surface-subtle p-2 text-xs"
                >
                  {m.image_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={resolveMediaUrl(m.image_url) || m.image_url}
                      alt={m.alt_text?.en || "Product media"}
                      className="h-24 w-full rounded object-cover"
                    />
                  ) : null}
                  <div className="mt-2 flex items-center justify-between">
                    <span>{m.is_primary ? "Primary" : `#${m.display_order}`}</span>
                    <Button
                      size="xs"
                      variant="ghost"
                      disabled={deleteMediaMutation.isPending}
                      onClick={() =>
                        deleteMediaMutation.mutate({
                          productUuid: mediaTarget.public_id,
                          mediaUuid: m.public_id,
                        })
                      }
                      aria-label="Delete image"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-danger" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-fg-muted">No images uploaded on this proposal yet.</p>
          )}

          <div className="space-y-3 border-t border-border pt-3">
            <FormField label="Image File" htmlFor="prop-media-file" required>
              <Input
                id="prop-media-file"
                type="file"
                accept="image/*"
                onChange={(e) => setMediaFile(e.target.files?.[0] || null)}
              />
            </FormField>
            <div className="grid gap-3 sm:grid-cols-2">
              <FormField label="Alt Text" htmlFor="prop-media-alt">
                <Input
                  id="prop-media-alt"
                  value={mediaAlt}
                  onChange={(e) => setMediaAlt(e.target.value)}
                />
              </FormField>
              <FormField label="Display Order" htmlFor="prop-media-order">
                <Input
                  id="prop-media-order"
                  type="number"
                  min="0"
                  value={mediaOrder}
                  onChange={(e) => setMediaOrder(e.target.value)}
                />
              </FormField>
            </div>
            <Checkbox
              id="prop-media-primary"
              label="Primary product image"
              checked={mediaPrimary}
              onChange={(e) => setMediaPrimary(e.target.checked)}
            />
            <div className="flex justify-end">
              <Button
                loading={uploadMediaMutation.isPending}
                onClick={() => uploadMediaMutation.mutate()}
              >
                Upload Image
              </Button>
            </div>
          </div>
        </div>
      </Dialog>

      {/* Submit Proposal Dialog */}
      <Dialog
        open={Boolean(submitTarget)}
        onClose={() => setSubmitTarget(null)}
        title="Submit Product Proposal for Review"
        description="Once submitted, platform administrators will review and approve, request changes, reject, or merge duplicates."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setSubmitTarget(null)}>
              Cancel
            </Button>
            <Button
              loading={submitProposalMutation.isPending}
              onClick={() => submitProposalMutation.mutate()}
            >
              Submit Proposal
            </Button>
          </div>
        }
      >
        <FormField label="Note for Reviewers (optional)" htmlFor="submit-prop-note">
          <Textarea
            id="submit-prop-note"
            rows={3}
            value={submitNote}
            onChange={(e) => setSubmitNote(e.target.value)}
          />
        </FormField>
      </Dialog>
    </div>
  );
}
