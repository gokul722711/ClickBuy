"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderTree, Layers, Plus, ShieldCheck, Tag } from "lucide-react";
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
import {
  createAdminAttribute,
  createAdminBrand,
  createAdminCategory,
  createAdminProduct,
  fetchAdminAttributes,
  fetchAdminBrands,
  fetchAdminCategories,
  fetchAdminModerationQueue,
  fetchAdminOffers,
  fetchAdminProducts,
  moderateAdminOffer,
  moderateAdminProduct,
} from "@/lib/adminApi";
import { getErrorMessage } from "@/lib/apiClient";
import { queryKeys } from "@/lib/queryClient";
import { formatCurrency, formatStatusLabel } from "@/lib/utils";

function modBadge(status) {
  if (status === "approved" || status === "published") return "success";
  if (status === "rejected" || status === "suspended") return "danger";
  if (status === "changes_requested") return "warning";
  return "info";
}

/**
 * Super Admin catalogue moderation, offer governance, and category/brand/attribute schema workspace (`/superadmin/catalogue`).
 */
export function AdminCatalogueView() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { hasAdminPermission } = useAuth();
  const canModerate = hasAdminPermission("platform.catalog.moderate");
  const canManageCatalog = hasAdminPermission("platform.catalog.manage");

  const [tab, setTab] = useState(canModerate ? "moderation" : "products");

  // Moderation dialogs
  const [productMod, setProductMod] = useState(null); // product object
  const [modAction, setModAction] = useState("approve");
  const [modReason, setModReason] = useState("");
  const [modNotes, setModNotes] = useState("");
  const [mergeTargetUuid, setMergeTargetUuid] = useState("");

  const [offerMod, setOfferMod] = useState(null);
  const [offerAction, setOfferAction] = useState("approve");
  const [offerReason, setOfferReason] = useState("");

  // Taxonomy / Canonical creation dialogs
  const [catOpen, setCatOpen] = useState(false);
  const [catForm, setCatForm] = useState({
    slug: "",
    name_en: "",
    parent_public_id: "",
    allows_products: true,
    is_active: true,
  });

  const [brandOpen, setBrandOpen] = useState(false);
  const [brandForm, setBrandForm] = useState({ slug: "", name_en: "", is_active: true });

  const [attrOpen, setAttrOpen] = useState(false);
  const [attrForm, setAttrForm] = useState({
    category_public_id: "",
    code: "",
    label_en: "",
    data_type: "text",
    is_filterable: true,
    is_variant_axis: false,
    inherit_to_children: true,
  });

  const [prodOpen, setProdOpen] = useState(false);
  const [prodForm, setProdForm] = useState({
    category_public_id: "",
    brand_public_id: "",
    slug: "",
    title_en: "",
    publish: true,
  });

  const modQueueQuery = useQuery({
    queryKey: [...queryKeys.admin, "moderation-queue"],
    queryFn: ({ signal }) => fetchAdminModerationQueue({}, { signal }),
    enabled: canModerate && tab === "moderation",
  });

  const offersQuery = useQuery({
    queryKey: [...queryKeys.admin, "offers"],
    queryFn: ({ signal }) => fetchAdminOffers({}, { signal }),
    enabled: canModerate && tab === "offers",
  });

  const productsQuery = useQuery({
    queryKey: [...queryKeys.admin, "products"],
    queryFn: ({ signal }) => fetchAdminProducts({}, { signal }),
    enabled: canManageCatalog && tab === "products",
  });

  const categoriesQuery = useQuery({
    queryKey: [...queryKeys.admin, "categories"],
    queryFn: ({ signal }) => fetchAdminCategories({ signal }),
    enabled: canManageCatalog,
  });

  const brandsQuery = useQuery({
    queryKey: [...queryKeys.admin, "brands"],
    queryFn: ({ signal }) => fetchAdminBrands({ signal }),
    enabled: canManageCatalog,
  });

  const attributesQuery = useQuery({
    queryKey: [...queryKeys.admin, "attributes"],
    queryFn: ({ signal }) => fetchAdminAttributes({}, { signal }),
    enabled: canManageCatalog && tab === "taxonomy",
  });

  const moderateProductMutation = useMutation({
    mutationFn: () =>
      moderateAdminProduct(productMod.public_id, {
        action: modAction,
        reason: modReason.trim(),
        notes: modNotes.trim(),
        target_product_public_id:
          modAction === "merge" && mergeTargetUuid.trim()
            ? mergeTargetUuid.trim()
            : undefined,
      }),
    onSuccess: () => {
      setProductMod(null);
      setModReason("");
      setModNotes("");
      setMergeTargetUuid("");
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Product moderation applied" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Moderation action failed",
        description: getErrorMessage(err),
      });
    },
  });

  const moderateOfferMutation = useMutation({
    mutationFn: () =>
      moderateAdminOffer(offerMod.public_id, {
        action: offerAction,
        reason: offerReason.trim(),
      }),
    onSuccess: () => {
      setOfferMod(null);
      setOfferReason("");
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Offer moderation applied" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Offer moderation failed",
        description: getErrorMessage(err),
      });
    },
  });

  const createCategoryMutation = useMutation({
    mutationFn: () =>
      createAdminCategory({
        slug: catForm.slug.trim(),
        name: { en: catForm.name_en.trim() },
        parent_public_id: catForm.parent_public_id || null,
        allows_products: catForm.allows_products,
        is_active: catForm.is_active,
      }),
    onSuccess: () => {
      setCatOpen(false);
      setCatForm({
        slug: "",
        name_en: "",
        parent_public_id: "",
        allows_products: true,
        is_active: true,
      });
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Category created" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Category creation failed",
        description: getErrorMessage(err),
      });
    },
  });

  const createBrandMutation = useMutation({
    mutationFn: () =>
      createAdminBrand({
        slug: brandForm.slug.trim(),
        name: { en: brandForm.name_en.trim() },
        is_active: brandForm.is_active,
      }),
    onSuccess: () => {
      setBrandOpen(false);
      setBrandForm({ slug: "", name_en: "", is_active: true });
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Brand created" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Brand creation failed",
        description: getErrorMessage(err),
      });
    },
  });

  const createAttributeMutation = useMutation({
    mutationFn: () =>
      createAdminAttribute({
        category_public_id: attrForm.category_public_id,
        code: attrForm.code.trim(),
        labels: { en: attrForm.label_en.trim() },
        data_type: attrForm.data_type,
        is_filterable: attrForm.is_filterable,
        is_variant_axis: attrForm.is_variant_axis,
        inherit_to_children: attrForm.inherit_to_children,
      }),
    onSuccess: () => {
      setAttrOpen(false);
      setAttrForm({
        category_public_id: "",
        code: "",
        label_en: "",
        data_type: "text",
        is_filterable: true,
        is_variant_axis: false,
        inherit_to_children: true,
      });
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Category attribute created" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Attribute creation failed",
        description: getErrorMessage(err),
      });
    },
  });

  const createProductMutation = useMutation({
    mutationFn: () =>
      createAdminProduct({
        category_public_id: prodForm.category_public_id,
        brand_public_id: prodForm.brand_public_id || null,
        slug: prodForm.slug.trim() || undefined,
        title: { en: prodForm.title_en.trim() },
        publish: prodForm.publish,
      }),
    onSuccess: () => {
      setProdOpen(false);
      setProdForm({
        category_public_id: "",
        brand_public_id: "",
        slug: "",
        title_en: "",
        publish: true,
      });
      queryClient.invalidateQueries({ queryKey: queryKeys.admin });
      toast({ variant: "success", title: "Canonical product created" });
    },
    onError: (err) => {
      toast({
        variant: "error",
        title: "Product creation failed",
        description: getErrorMessage(err),
      });
    },
  });

  const queueItems = Array.isArray(modQueueQuery.data?.results)
    ? modQueueQuery.data.results
    : Array.isArray(modQueueQuery.data)
      ? modQueueQuery.data
      : [];
  const offers = Array.isArray(offersQuery.data?.results)
    ? offersQuery.data.results
    : Array.isArray(offersQuery.data)
      ? offersQuery.data
      : [];
  const products = Array.isArray(productsQuery.data?.results)
    ? productsQuery.data.results
    : [];
  const categories = Array.isArray(categoriesQuery.data?.results)
    ? categoriesQuery.data.results
    : Array.isArray(categoriesQuery.data)
      ? categoriesQuery.data
      : [];
  const brands = Array.isArray(brandsQuery.data?.results)
    ? brandsQuery.data.results
    : Array.isArray(brandsQuery.data)
      ? brandsQuery.data
      : [];
  const attributes = Array.isArray(attributesQuery.data?.results)
    ? attributesQuery.data.results
    : Array.isArray(attributesQuery.data)
      ? attributesQuery.data
      : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Catalogue Governance (R-07 / P-04)"
        title="Catalogue, Moderation & Taxonomy"
        description="Moderate vendor product proposals, govern commercial offers, and manage ClickBuy canonical categories, brands, and dynamic attributes."
        actions={
          <div className="flex flex-wrap gap-2">
            {canModerate ? (
              <>
                <Button
                  size="sm"
                  variant={tab === "moderation" ? "primary" : "outline"}
                  onClick={() => setTab("moderation")}
                >
                  <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                  Product Moderation
                </Button>
                <Button
                  size="sm"
                  variant={tab === "offers" ? "primary" : "outline"}
                  onClick={() => setTab("offers")}
                >
                  <Tag className="h-4 w-4" aria-hidden="true" />
                  Vendor Offers
                </Button>
              </>
            ) : null}
            {canManageCatalog ? (
              <>
                <Button
                  size="sm"
                  variant={tab === "products" ? "primary" : "outline"}
                  onClick={() => setTab("products")}
                >
                  <Layers className="h-4 w-4" aria-hidden="true" />
                  Canonical Products
                </Button>
                <Button
                  size="sm"
                  variant={tab === "taxonomy" ? "primary" : "outline"}
                  onClick={() => setTab("taxonomy")}
                >
                  <FolderTree className="h-4 w-4" aria-hidden="true" />
                  Taxonomy & Attributes
                </Button>
              </>
            ) : null}
          </div>
        }
      />

      {tab === "moderation" && canModerate ? (
        modQueueQuery.isLoading ? (
          <PageLoadingState label="Loading product moderation queue..." />
        ) : modQueueQuery.isError ? (
          <ErrorState
            title="Unable to load moderation queue"
            message={getErrorMessage(modQueueQuery.error)}
          />
        ) : queueItems.length === 0 ? (
          <EmptyState
            title="Moderation queue is clear"
            description="Pending vendor product proposals awaiting platform approval will appear here."
          />
        ) : (
          <div className="space-y-3">
            {queueItems.map((item) => (
              <Card key={item.public_id}>
                <CardContent className="flex flex-wrap items-start justify-between gap-4 py-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-fg">
                        {typeof item.title === "object" ? item.title?.en : item.title}
                      </span>
                      <Badge variant={modBadge(item.moderation_status)}>
                        {formatStatusLabel(item.moderation_status)}
                      </Badge>
                    </div>
                    <p className="text-xs text-fg-muted">
                      Slug: <span className="font-mono">{item.slug}</span> · Category:{" "}
                      {item.category_slug} · Proposed by Vendor{" "}
                      <span className="font-mono">{item.proposed_by_vendor_public_id}</span>
                    </p>
                  </div>
                  <Button
                    size="xs"
                    onClick={() => {
                      setProductMod(item);
                      setModAction("approve");
                      setModReason("");
                      setModNotes("");
                      setMergeTargetUuid("");
                    }}
                  >
                    Moderate Proposal
                  </Button>
                </CardContent>
              </Card>
            ))}
          </div>
        )
      ) : null}

      {tab === "offers" && canModerate ? (
        offersQuery.isLoading ? (
          <PageLoadingState label="Loading vendor offers..." />
        ) : offersQuery.isError ? (
          <ErrorState
            title="Unable to load offers"
            message={getErrorMessage(offersQuery.error)}
          />
        ) : offers.length === 0 ? (
          <EmptyState title="No vendor offers found" />
        ) : (
          <Card>
            <CardContent className="overflow-x-auto p-0">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                  <tr>
                    <th className="px-4 py-3">Product / Vendor</th>
                    <th className="px-4 py-3">SKU</th>
                    <th className="px-4 py-3">Price</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Moderation</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {offers.map((o) => (
                    <tr key={o.public_id}>
                      <td className="px-4 py-3">
                        <div className="font-medium text-fg">{o.product_title}</div>
                        <div className="text-xs text-fg-muted">{o.vendor_slug}</div>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs">{o.vendor_sku}</td>
                      <td className="px-4 py-3">{formatCurrency(o.price, o.currency)}</td>
                      <td className="px-4 py-3">
                        <Badge variant="neutral">{formatStatusLabel(o.status)}</Badge>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={modBadge(o.moderation_status)}>
                          {formatStatusLabel(o.moderation_status)}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Button
                          size="xs"
                          variant="outline"
                          onClick={() => {
                            setOfferMod(o);
                            setOfferAction(
                              o.moderation_status === "suspended" ? "reactivate" : "suspend",
                            );
                            setOfferReason("");
                          }}
                        >
                          Moderate
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        )
      ) : null}

      {tab === "products" && canManageCatalog ? (
        <div className="space-y-4">
          <div className="flex justify-end">
            <Button size="sm" onClick={() => setProdOpen(true)}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              New Canonical Product
            </Button>
          </div>
          {productsQuery.isLoading ? (
            <PageLoadingState label="Loading canonical products..." />
          ) : productsQuery.isError ? (
            <ErrorState
              title="Unable to load canonical products"
              message={getErrorMessage(productsQuery.error)}
            />
          ) : products.length === 0 ? (
            <EmptyState title="No canonical products yet" />
          ) : (
            <Card>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-border bg-surface-subtle text-xs uppercase text-fg-muted">
                    <tr>
                      <th className="px-4 py-3">Title</th>
                      <th className="px-4 py-3">Category</th>
                      <th className="px-4 py-3">Moderation</th>
                      <th className="px-4 py-3">Variants</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {products.map((p) => (
                      <tr key={p.public_id}>
                        <td className="px-4 py-3">
                          <div className="font-medium text-fg">
                            {typeof p.title === "object" ? p.title?.en : p.title}
                          </div>
                          <div className="font-mono text-xs text-fg-muted">{p.slug}</div>
                        </td>
                        <td className="px-4 py-3 text-xs">{p.category_slug}</td>
                        <td className="px-4 py-3">
                          <Badge variant={modBadge(p.moderation_status)}>
                            {formatStatusLabel(p.moderation_status)}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 text-xs">{p.variants?.length ?? 0}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </div>
      ) : null}

      {tab === "taxonomy" && canManageCatalog ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Categories ({categories.length})</CardTitle>
              <Button size="xs" onClick={() => setCatOpen(true)}>
                + Category
              </Button>
            </CardHeader>
            <CardContent className="max-h-96 space-y-2 overflow-y-auto text-xs">
              {categories.map((c) => (
                <div
                  key={c.public_id}
                  className="flex items-center justify-between rounded border border-border px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-fg">
                      {typeof c.name === "object" ? c.name?.en : c.name}
                    </div>
                    <div className="font-mono text-fg-muted">{c.slug}</div>
                  </div>
                  <Badge variant={c.is_active ? "success" : "neutral"}>
                    {c.allows_products ? "Leaf" : "Parent"}
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Brands ({brands.length})</CardTitle>
              <Button size="xs" onClick={() => setBrandOpen(true)}>
                + Brand
              </Button>
            </CardHeader>
            <CardContent className="max-h-96 space-y-2 overflow-y-auto text-xs">
              {brands.map((b) => (
                <div
                  key={b.public_id}
                  className="flex items-center justify-between rounded border border-border px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-fg">
                      {typeof b.name === "object" ? b.name?.en : b.name}
                    </div>
                    <div className="font-mono text-fg-muted">{b.slug}</div>
                  </div>
                  <Badge variant={b.is_active ? "success" : "neutral"}>
                    {b.is_active ? "Active" : "Inactive"}
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Attributes ({attributes.length})</CardTitle>
              <Button size="xs" onClick={() => setAttrOpen(true)}>
                + Attribute
              </Button>
            </CardHeader>
            <CardContent className="max-h-96 space-y-2 overflow-y-auto text-xs">
              {attributes.map((a) => (
                <div
                  key={a.public_id}
                  className="flex items-center justify-between rounded border border-border px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-fg">
                      {typeof a.labels === "object" ? a.labels?.en : a.code}
                    </div>
                    <div className="font-mono text-fg-muted">
                      {a.code} · {a.data_type} · {a.category_slug}
                    </div>
                  </div>
                  <Badge variant="info">
                    {a.is_variant_axis ? "Variant Axis" : "Spec"}
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* Moderate Product Modal */}
      <Dialog
        open={Boolean(productMod)}
        onClose={() => setProductMod(null)}
        title="Moderate Product Proposal"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setProductMod(null)}>
              Cancel
            </Button>
            <Button
              loading={moderateProductMutation.isPending}
              onClick={() => moderateProductMutation.mutate()}
            >
              Submit Decision
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Moderation Action" htmlFor="mod-act">
            <Select
              id="mod-act"
              value={modAction}
              onChange={(e) => setModAction(e.target.value)}
            >
              <option value="approve">Approve & Publish</option>
              <option value="request_changes">Request Changes</option>
              <option value="reject">Reject Proposal</option>
              <option value="suspend">Suspend Product</option>
              <option value="merge">Merge Duplicate Into Canonical Product</option>
            </Select>
          </FormField>
          {modAction === "merge" ? (
            <FormField label="Target Canonical Product UUID" htmlFor="mod-merge" required>
              <Input
                id="mod-merge"
                value={mergeTargetUuid}
                onChange={(e) => setMergeTargetUuid(e.target.value)}
                placeholder="UUID of existing approved canonical product"
              />
            </FormField>
          ) : null}
          <FormField label="Reason (shown to vendor)" htmlFor="mod-reason">
            <Textarea
              id="mod-reason"
              rows={2}
              value={modReason}
              onChange={(e) => setModReason(e.target.value)}
            />
          </FormField>
          <FormField label="Internal Moderation Notes" htmlFor="mod-notes">
            <Textarea
              id="mod-notes"
              rows={2}
              value={modNotes}
              onChange={(e) => setModNotes(e.target.value)}
            />
          </FormField>
        </div>
      </Dialog>

      {/* Moderate Offer Modal */}
      <Dialog
        open={Boolean(offerMod)}
        onClose={() => setOfferMod(null)}
        title={`Moderate Offer · ${offerMod?.vendor_sku || ""}`}
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setOfferMod(null)}>
              Cancel
            </Button>
            <Button
              loading={moderateOfferMutation.isPending}
              onClick={() => moderateOfferMutation.mutate()}
            >
              Apply Action
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Action" htmlFor="omod-act">
            <Select
              id="omod-act"
              value={offerAction}
              onChange={(e) => setOfferAction(e.target.value)}
            >
              <option value="approve">Approve</option>
              <option value="suspend">Suspend</option>
              <option value="reactivate">Reactivate</option>
            </Select>
          </FormField>
          <FormField label="Reason" htmlFor="omod-reason">
            <Textarea
              id="omod-reason"
              rows={2}
              value={offerReason}
              onChange={(e) => setOfferReason(e.target.value)}
            />
          </FormField>
        </div>
      </Dialog>

      {/* Create Category Modal */}
      <Dialog
        open={catOpen}
        onClose={() => setCatOpen(false)}
        title="Create Category"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setCatOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={createCategoryMutation.isPending}
              onClick={() => createCategoryMutation.mutate()}
            >
              Create
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Name (English)" htmlFor="cat-name" required>
            <Input
              id="cat-name"
              value={catForm.name_en}
              onChange={(e) => setCatForm((f) => ({ ...f, name_en: e.target.value }))}
            />
          </FormField>
          <FormField label="Slug" htmlFor="cat-slug" required>
            <Input
              id="cat-slug"
              value={catForm.slug}
              onChange={(e) => setCatForm((f) => ({ ...f, slug: e.target.value }))}
            />
          </FormField>
          <FormField label="Parent Category" htmlFor="cat-parent">
            <Select
              id="cat-parent"
              value={catForm.parent_public_id}
              onChange={(e) =>
                setCatForm((f) => ({ ...f, parent_public_id: e.target.value }))
              }
            >
              <option value="">Top-level root category</option>
              {categories.map((c) => (
                <option key={c.public_id} value={c.public_id}>
                  {typeof c.name === "object" ? c.name?.en : c.slug}
                </option>
              ))}
            </Select>
          </FormField>
          <Checkbox
            id="cat-leaf"
            label="Allows products directly"
            checked={catForm.allows_products}
            onChange={(e) =>
              setCatForm((f) => ({ ...f, allows_products: e.target.checked }))
            }
          />
        </div>
      </Dialog>

      {/* Create Brand Modal */}
      <Dialog
        open={brandOpen}
        onClose={() => setBrandOpen(false)}
        title="Create Brand"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setBrandOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={createBrandMutation.isPending}
              onClick={() => createBrandMutation.mutate()}
            >
              Create
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Brand Name (English)" htmlFor="br-name" required>
            <Input
              id="br-name"
              value={brandForm.name_en}
              onChange={(e) => setBrandForm((f) => ({ ...f, name_en: e.target.value }))}
            />
          </FormField>
          <FormField label="Slug" htmlFor="br-slug" required>
            <Input
              id="br-slug"
              value={brandForm.slug}
              onChange={(e) => setBrandForm((f) => ({ ...f, slug: e.target.value }))}
            />
          </FormField>
        </div>
      </Dialog>

      {/* Create Category Attribute Modal */}
      <Dialog
        open={attrOpen}
        onClose={() => setAttrOpen(false)}
        title="Create Category Attribute"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAttrOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={createAttributeMutation.isPending}
              onClick={() => createAttributeMutation.mutate()}
            >
              Create
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Category" htmlFor="attr-cat" required>
            <Select
              id="attr-cat"
              value={attrForm.category_public_id}
              onChange={(e) =>
                setAttrForm((f) => ({ ...f, category_public_id: e.target.value }))
              }
            >
              <option value="">Select category...</option>
              {categories.map((c) => (
                <option key={c.public_id} value={c.public_id}>
                  {typeof c.name === "object" ? c.name?.en : c.slug}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Attribute Label (English)" htmlFor="attr-lbl" required>
            <Input
              id="attr-lbl"
              value={attrForm.label_en}
              onChange={(e) => setAttrForm((f) => ({ ...f, label_en: e.target.value }))}
            />
          </FormField>
          <FormField label="Code" htmlFor="attr-code" required>
            <Input
              id="attr-code"
              value={attrForm.code}
              onChange={(e) => setAttrForm((f) => ({ ...f, code: e.target.value }))}
              placeholder="e.g. color, ram_gb"
            />
          </FormField>
          <FormField label="Data Type" htmlFor="attr-type">
            <Select
              id="attr-type"
              value={attrForm.data_type}
              onChange={(e) =>
                setAttrForm((f) => ({ ...f, data_type: e.target.value }))
              }
            >
              <option value="text">Text</option>
              <option value="integer">Integer</option>
              <option value="decimal">Decimal</option>
              <option value="boolean">Boolean</option>
              <option value="select">Select</option>
              <option value="multiselect">Multi-select</option>
              <option value="date">Date</option>
            </Select>
          </FormField>
          <Checkbox
            id="attr-var"
            label="Use as purchasable variant axis"
            checked={attrForm.is_variant_axis}
            onChange={(e) =>
              setAttrForm((f) => ({ ...f, is_variant_axis: e.target.checked }))
            }
          />
          <Checkbox
            id="attr-inh"
            label="Inherit to child categories"
            checked={attrForm.inherit_to_children}
            onChange={(e) =>
              setAttrForm((f) => ({ ...f, inherit_to_children: e.target.checked }))
            }
          />
        </div>
      </Dialog>

      {/* Create Canonical Product Modal */}
      <Dialog
        open={prodOpen}
        onClose={() => setProdOpen(false)}
        title="Create Canonical Product"
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setProdOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={createProductMutation.isPending}
              onClick={() => createProductMutation.mutate()}
            >
              Create Product
            </Button>
          </div>
        }
      >
        <div className="space-y-3">
          <FormField label="Category" htmlFor="cprod-cat" required>
            <Select
              id="cprod-cat"
              value={prodForm.category_public_id}
              onChange={(e) =>
                setProdForm((f) => ({ ...f, category_public_id: e.target.value }))
              }
            >
              <option value="">Select leaf category...</option>
              {categories.map((c) => (
                <option key={c.public_id} value={c.public_id} disabled={!c.allows_products}>
                  {typeof c.name === "object" ? c.name?.en : c.slug}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Brand" htmlFor="cprod-brand">
            <Select
              id="cprod-brand"
              value={prodForm.brand_public_id}
              onChange={(e) =>
                setProdForm((f) => ({ ...f, brand_public_id: e.target.value }))
              }
            >
              <option value="">Unbranded</option>
              {brands.map((b) => (
                <option key={b.public_id} value={b.public_id}>
                  {typeof b.name === "object" ? b.name?.en : b.slug}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Title (English)" htmlFor="cprod-title" required>
            <Input
              id="cprod-title"
              value={prodForm.title_en}
              onChange={(e) => setProdForm((f) => ({ ...f, title_en: e.target.value }))}
            />
          </FormField>
          <FormField label="Slug (optional)" htmlFor="cprod-slug">
            <Input
              id="cprod-slug"
              value={prodForm.slug}
              onChange={(e) => setProdForm((f) => ({ ...f, slug: e.target.value }))}
            />
          </FormField>
          <Checkbox
            id="cprod-pub"
            label="Publish immediately"
            checked={prodForm.publish}
            onChange={(e) => setProdForm((f) => ({ ...f, publish: e.target.checked }))}
          />
        </div>
      </Dialog>
    </div>
  );
}
