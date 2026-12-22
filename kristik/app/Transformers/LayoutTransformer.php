<?php

namespace App\Transformers;

use App\Models\MyLayout;
use League\Fractal\TransformerAbstract;

class LayoutTransformer extends TransformerAbstract
{
    /**
     * List of resources to automatically include
     *
     * @var array
     */
    protected $defaultIncludes = [
        'user'
    ];
    
    /**
     * List of resources possible to include
     *
     * @var array
     */
    protected $availableIncludes = [
        'user'
    ];
    
    /**
     * A Fractal transformer.
     *
     * @return array
     */
    public function transform(MyLayout $layout)
    {
        return [
            'id' => (int) $layout->id,
            'name' => $layout->name,
            'type' => $layout->type->type,
            'metadata' => json_decode($layout->meta),
            // 'metadata' => 'storage/' . $layout->url,
            'thumbnail' => 'storage/' . $layout->thumbnail_url,
            'created_at' => $layout->created_at,
            'updated_at' => $layout->updated_at,
        ];
    }

    public function includeUser(MyLayout $layout) {
        $user = $layout->user;

        return $this->item($user, new UserTransformer);
    }
}
