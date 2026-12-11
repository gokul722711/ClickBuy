# ClickBuy – Multi-Vendor E-Commerce Platform
## Product Requirements Document (PRD)

**Version:** 1.5  
**Document Status:** Updated Baseline  
**Product Name:** ClickBuy  
**Product Type:** Centralized Multi-Vendor E-Commerce Marketplace

---

## 1. Product Overview

ClickBuy is a centralized multi-vendor e-commerce platform that enables multiple vendors to sell products through a common customer-facing marketplace.

Customers can discover products from different vendors, add products to a shared cart, and complete purchases through a common checkout process. Vendors manage their own products, pricing, inventory, orders, and shipping through dedicated vendor portals.

The platform will provide centralized administration while maintaining appropriate vendor-level data isolation and access control.

**Core objectives:**
- Establish a centralized marketplace for multiple vendors.
- Provide a common shopping experience for customers.
- Enable vendors to independently manage their business operations.
- Support scalable product catalogue and inventory management.
- Maintain shared customer, cart, checkout, and order infrastructure.
- Build a foundation that can accommodate larger vendors and future branded storefronts.

## 2. Business Model

ClickBuy will initially operate as a centralized multi-vendor marketplace.

- Multiple vendors operate within one marketplace.
- Customers use a common customer account.
- Products are discoverable through centralized search and category browsing.
- Different vendors may offer the same product at different prices.
- Customers can purchase products from multiple vendors in one checkout.
- Orders are separated into vendor-specific sub-orders for fulfilment.
- Vendors manage their own shipping and delivery updates.
- Platform administrators oversee marketplace operations.

The platform will maintain a distinction between the common product catalogue and vendor-specific product offers.

## 3. Development Phases

### Phase 1 – Initial Centralized Marketplace

The initial development scope includes:

- Customer registration, authentication, and account management.
- Vendor registration, onboarding, and approval.
- Dedicated vendor management portal.
- Centralized product catalogue.
- Category-specific product attributes and filters.
- Vendor-specific product offers, SKUs, and pricing.
- Vendor-level inventory management.
- Centralized product discovery and search.
- Multi-vendor shopping cart.
- Shared checkout process.
- Parent orders and vendor-specific sub-orders.
- Vendor-managed shipping and manual tracking.
- Basic payment abstraction with simulated payment processing.
- Centralized administration.
- Configurable roles and permissions.
- Internationalization and language preferences.

**Phase 1 exclusions:**
- Independent branded vendor storefronts.
- Vendor-specific domains or subdomains.
- Separate vendor shopping and checkout systems.
- Advanced storefront customization.
- Enterprise-level catalogue and inventory integrations.
- Real payment gateway integration without approval.
- Centralized logistics provider integration.
- Complete commission, settlement, and financial reconciliation systems.

### Phase 2 – Large Vendor and Enterprise Enhancements

After the initial marketplace has been developed, the platform may be extended to support larger vendors through optional branded storefronts and enhanced operational capabilities.

Potential features include:

- Dedicated branded vendor storefront pages.
- Storefront branding, banners, collections, and featured products.
- Storefront discovery and promotion through the main marketplace.
- Storefront-specific browsing and merchandising.
- URL-based storefront access, such as `marketplace.com/stores/vendor-name`.
- Multiple warehouses and inventory locations.
- Bulk catalogue and inventory management.
- Advanced vendor staff roles and permissions.
- Enterprise APIs and external system integrations.
- Advanced vendor analytics.

These storefronts will use the existing shared catalogue, vendor offers, inventory, customer accounts, cart, checkout, and order infrastructure. They will not introduce independent commerce systems.

**Architecture consideration:** Although branded storefronts are deferred, the initial architecture should maintain clear separation between vendors, common products, vendor offers, and inventory to support future expansion without major redesign.

## 4. User Categories and Access Control

The platform will support three primary user categories.

### 4.1 Platform Administrators
- Super Administrator
- Operations Administrator
- Finance Administrator
- Support Administrator

### 4.2 Vendor Users
- Vendor Owner
- Store Manager
- Product Manager
- Inventory Manager
- Order Manager
- Finance Staff

### 4.3 Customers
- Registered Customer

Roles and permissions must be configurable through a role-based access control (RBAC) system rather than relying entirely on hardcoded account types.

Vendor users must only access information and operations belonging to their authorized vendor organization.

## 5. Customer Portal

### 5.1 Account Management
- Customer registration and login.
- Account verification.
- Password recovery.
- Customer profile management.
- Multiple delivery addresses.
- Language preference management.
- Order history.

### 5.2 Product Discovery
- Browse hierarchical product categories.
- Search products.
- Filter and sort search results.
- View product details, images, specifications, and variants.
- Compare offers from different vendors.
- View vendor information.
- Check product availability.
- View estimated delivery information.

### 5.3 Shopping Cart
- Add products from multiple vendors.
- Update product quantities.
- Remove products.
- View vendor-wise cart items.
- View product prices and applicable charges.
- Revalidate stock availability and pricing before checkout.

### 5.4 Checkout
- Authentication required before purchasing.
- Select or add delivery address.
- Review products and quantities.
- View delivery estimates and charges.
- Select an available payment flow.
- Confirm the order.
- Receive order confirmation.

Guest checkout will not be supported in the initial release.

### 5.5 Order Management
- View complete order history.
- View parent order details.
- View individual vendor sub-orders.
- Track vendor-wise fulfilment.
- View shipment and tracking updates.
- Access cancellation and return information.
- Receive order-related notifications.

## 6. Vendor Portal

### 6.1 Vendor Registration and Onboarding
- Vendor registration.
- Business information submission.
- Document submission.
- Application status tracking.
- Admin approval or rejection.
- Vendor activation, suspension, and reactivation.

### 6.2 Product Management
- Create, view, update, and manage product listings.
- Select platform-approved categories.
- Enter category-specific attributes and specifications.
- Upload product images.
- Manage product variants.
- Define vendor-specific SKU and pricing.
- Submit products for moderation where required.
- Manage product availability.

### 6.3 Inventory Management
- Maintain stock quantities.
- View available and reserved inventory.
- Update inventory.
- Track stock movements.
- Configure low-stock alerts.
- Prevent overselling through transaction-safe stock management.

### 6.4 Order Management
- View orders assigned to the vendor.
- Process and prepare orders.
- Update packing and dispatch status.
- Manage vendor-specific shipments.
- Enter courier and tracking details.
- Update delivery progress.
- Handle permitted cancellations and returns.

### 6.5 Finance and Reports
- View sales summaries.
- View order totals.
- View payment status.
- Access basic refund information.
- View relevant business reports.

The initial finance module will remain informational and operational. A complete financial settlement and reconciliation system is outside the initial scope.

## 7. Platform Administration

The administration portal will provide centralized control over marketplace operations.

### 7.1 Vendor Administration
- Review vendor applications.
- Approve or reject vendor registrations.
- Verify submitted business information.
- Activate, suspend, or reactivate vendors.
- Monitor vendor activity and performance.

### 7.2 Customer Administration
- Search and view customer accounts.
- Support customer-related issues.
- Apply authorized account restrictions.
- Review relevant security flags and audit records.

### 7.3 Catalogue Administration
- Create and manage product categories.
- Configure category-specific attributes.
- Configure product filters and specifications.
- Manage brands.
- Review and moderate product listings.

### 7.4 Order and Fulfilment Administration
- Monitor parent orders and vendor sub-orders.
- Investigate fulfilment issues.
- Monitor delivery progress.
- Handle escalations.
- Manage permitted cancellations and returns.

### 7.5 Platform Configuration
- Configure user roles and permissions.
- Manage platform settings.
- Maintain audit logs.
- View basic operational reports.
- Configure marketplace homepage content and featured sections.

## 8. Product Catalogue and Category Management

The product catalogue must support hierarchical categories and category-specific attributes.

### 8.1 Product Category Structure

Illustrative categories include:

- **Fashion**
  - Men's Clothing
    - Shirts
    - Trousers
  - Women's Clothing
    - Dresses
    - Tops
  - Footwear

- **Electronics**
  - Mobiles
  - Laptops
  - Televisions

- **Home and Kitchen**
- **Grocery and Food**
- **Beauty and Personal Care**
- **Books**
- **Sports and Fitness**
- **Automotive Accessories**

The category hierarchy must be configurable and expandable.

### 8.2 Category-Specific Attributes

Each category must support configurable attributes with properties such as:

- Attribute name.
- Data type.
- Unit of measurement.
- Allowed values.
- Required or optional status.
- Filterable status.
- Searchable status.
- Specification display status.
- Variant-defining status.
- Validation rules.
- Localization support.
- Display order.

### 8.3 Filters, Specifications, and Variants

These concepts must be handled separately.

- **Filters:** Help customers narrow down product search results.
- **Specifications:** Describe product characteristics.
- **Variants:** Represent purchasable variations of a product.

Example – Shirts:

| Attribute | Purpose |
|---|---|
| Brand | Filter and specification |
| Colour | Filter and potentially variant |
| Size | Filter and potentially variant |
| Pattern | Filter and specification |
| Fabric | Specification |
| Collar Type | Specification |
| Fit | Filter and specification |
| Delivery Estimate | Offer or fulfilment-related information |

Category-specific forms and filters must be generated from configuration rather than hardcoded into the application.

### 8.4 Product and Vendor Offer Separation

The catalogue must distinguish between common product information and vendor-specific selling information.

**Product**
- Common product identity.
- Product name and description.
- Brand and category.
- Specifications.
- Product images.
- Variant definitions.

**Vendor Offer**
- Vendor association.
- Vendor-specific SKU.
- Vendor-specific price.
- Availability and selling conditions.

**Inventory**
- Vendor stock quantity.
- Available and reserved quantity.
- Inventory movements.
- Stock updates and adjustments.

This separation allows multiple vendors to sell the same common product with different prices, SKUs, and stock quantities.

## 9. Delivery Estimates

Delivery estimates will initially be based on vendor-managed shipping information.

Relevant factors include:

- Customer delivery PIN code.
- Vendor dispatch location.
- Product stock availability.
- Vendor handling and preparation time.
- Vendor-provided shipping estimates.
- Order placement time.

Vendors will manage their shipping arrangements and manually update tracking information.

The platform should provide an extensible delivery model to support future logistics integrations.

## 10. Orders and Fulfilment

The platform must support a shared checkout with vendor-specific fulfilment.

### 10.1 Order Structure

A single customer checkout may contain products from multiple vendors.

The system will create:

- **Parent Order:** Represents the customer's complete purchase.
- **Vendor Sub-Orders:** Separate fulfilment records for each participating vendor.
- **Order Items:** Individual products and quantities associated with the relevant vendor sub-order.

### 10.2 Fulfilment Responsibilities

**Customer**
- Views the complete parent order.
- Views vendor-wise sub-orders.
- Tracks individual vendor shipments.

**Vendor**
- Accesses only their own sub-orders.
- Processes and prepares assigned orders.
- Manages shipping and tracking updates.
- Updates fulfilment status.

**Administrator**
- Monitors parent orders and sub-orders.
- Investigates fulfilment issues.
- Handles operational escalations.

### 10.3 Order Status and Tracking

The platform must maintain order status history and tracking events.

Vendor shipment updates should be reflected in the relevant customer order views.

Vendor identity must remain visible on product listings, cart items, and order details.

## 11. Initial Payment Scope

The initial release will use a payment abstraction rather than implementing a complete payment and financial settlement system.

Initial capabilities:

- Payment provider abstraction/interface.
- Simulated payment provider.
- Payment attempt records.
- Payment status tracking.
- Association between payment attempts and orders.
- Success and failure handling.
- Basic transaction reference storage.
- Safe handling of duplicate callbacks if real integrations are introduced later.

The following are deferred:

- Real payment gateway integration.
- Advanced commission calculation.
- Vendor settlement processing.
- Complete financial ledger.
- Automated reconciliation.
- Multi-provider payment routing.
- Automated split payments.

The actual payment collection model and payment provider remain open decisions and require approval before implementation.

## 12. Internationalization and Localization

ClickBuy must support multiple languages and regional settings.

Requirements:

- Detect the customer's browser or system language.
- Automatically select a supported language where possible.
- Use a default language when the detected language is unsupported.
- Provide a manual language selector.
- Persist the customer's language preference.
- Support localized user interface text.
- Support localization of categories and product attributes.
- Support localized product information where available.
- Format dates, numbers, and currencies according to regional conventions.

Language, currency, country, timezone, and tax jurisdiction must be treated as separate configuration concerns.

## 13. Non-Functional Requirements

### 13.1 Security
- Secure authentication and authorization.
- Vendor-level data isolation.
- Protection of customer information.
- Server-side input validation.
- Secure file and image uploads.
- Rate limiting for sensitive operations.
- Audit logging for important activities.
- Secure secrets and configuration management.

### 13.2 Performance
- Pagination for large datasets.
- Appropriate database indexing.
- Efficient product search and filtering.
- Caching where appropriate.
- Background processing for time-consuming operations.

### 13.3 Reliability
- Transaction-safe inventory updates.
- Prevention of overselling.
- Safe checkout and order creation.
- Idempotent handling of critical operations.
- Reliable order and status history.
- Backup and recovery mechanisms.

### 13.4 Maintainability
- Modular backend architecture.
- Reusable frontend components.
- Automated testing.
- API documentation.
- Consistent coding standards.
- Configurable category and attribute management.

### 13.5 Scalability and Deployment
- Container-ready application components.
- Stateless application workloads where practical.
- Support for background workers.
- Compatibility with Linux-based hosting.
- Kubernetes deployment readiness.
- Extensible vendor and catalogue architecture.

## 14. Future Scope

Potential enhancements beyond the initial release include:

- Branded vendor storefronts.
- Advanced vendor merchandising.
- Real payment gateway integration.
- Commission and settlement management.
- Complete financial ledger and reconciliation.
- Centralized logistics integrations.
- Advanced delivery management.
- AI-powered shopping assistant.
- Natural-language and visual product search.
- Personalized product recommendations.
- Demand forecasting.
- Advanced vendor analytics.
- Enterprise catalogue and inventory integrations.

These features will be evaluated and prioritized separately after the initial marketplace is established.

## 15. Initial Acceptance Criteria

The initial release will be considered functionally acceptable when:

1. Administrators can review and approve vendor registrations.
2. Vendors can manage their own product listings.
3. Products support configurable category-specific attributes.
4. Customers can search, filter, and browse products.
5. Vendor identity is visible on product listings and order details.
6. Customers must authenticate before purchasing.
7. Customers can add products from multiple vendors to one cart.
8. Checkout creates a parent order and appropriate vendor sub-orders.
9. Vendors can access and manage only their own sub-orders.
10. Vendors can manage inventory and shipping updates.
11. Customers can view parent orders and vendor-wise fulfilment.
12. Inventory operations prevent overselling.
13. Administrators can monitor marketplace operations.
14. Cross-vendor data access is restricted and tested.
15. Browser language detection and manual language selection work.
16. User roles and permissions are configurable.
17. Product information is separated from vendor offers and inventory.
18. Category forms and filters are configuration-driven.
19. Order history supports parent and sub-order views.
20. Administrators can configure marketplace homepage content.
21. The initial release operates as a centralized marketplace without independent branded vendor storefronts.
22. A simulated payment flow is available without requiring a real payment gateway.
23. Centralized logistics integration is not required for the initial release.

## 16. Open Decisions

The following decisions require further discussion before their respective implementation stages:

- Payment collection model and payment provider.
- Commission and vendor settlement policy.
- Supported countries, currencies, and languages.
- Product moderation and approval policy.
- Cancellation and return policies.
- Taxation and invoicing requirements.
- Production hosting and infrastructure configuration.
- Detailed enterprise vendor requirements for Phase 2.
- Delivery charge calculation and shipping policy.

---

**Document End**

**Product:** ClickBuy  
**Version:** 1.5  
**Scope:** Initial Centralized Multi-Vendor Marketplace  
**Future Direction:** Optional Branded Vendor Storefronts and Enterprise Capabilities
